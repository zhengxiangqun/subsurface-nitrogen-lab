"""Mixed-form Richards FV solver, z positive downward, SI metres/days.

Cell water storage is solved implicitly; the SAME face fluxes transport solute.
No bucket drainage or fitted pore velocity enters these equations.
"""
import ast
import math
import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.linalg import spsolve
from .expressions import Expression

RETENTION = 'theta_r+(theta_s-theta_r)/(1+(alpha*max(-h,0))**n)**(1-1/n)'
CONDUCTIVITY = 'ksat*Se**0.5*(1-(1-Se**(1/(1-1/n)))**(1-1/n))**2'

def field_expression(expression, values):
    """Array interpreter of the already validated restricted AST; never eval."""
    functions=dict(exp=np.exp,log=np.log,sqrt=np.sqrt,sin=np.sin,cos=np.cos,
                   abs=np.abs,clamp=lambda x,a,b:np.maximum(a,np.minimum(b,x)))
    def visit(node):
        if isinstance(node,ast.Constant):return node.value
        if isinstance(node,ast.Name):return values[node.id]
        if isinstance(node,ast.UnaryOp):return (-1 if isinstance(node.op,ast.USub) else 1)*visit(node.operand)
        if isinstance(node,ast.BinOp):
            a,b=visit(node.left),visit(node.right)
            if isinstance(node.op,ast.Pow):
                if np.any((np.abs(b)>64) & ~((np.asarray(a)>=0)&(np.asarray(a)<=1)&(np.asarray(b)>=0))):raise ValueError('Exponent exceeds safe bounds')
                return np.power(a,b)
            return {ast.Add:np.add,ast.Sub:np.subtract,ast.Mult:np.multiply,ast.Div:np.divide}[type(node.op)](a,b)
        if isinstance(node,ast.Call):
            args=[visit(a) for a in node.args];name=node.func.id
            if name in ('min','max'):
                result=args[0]
                for a in args[1:]:result=(np.minimum if name=='min' else np.maximum)(result,a)
                return result
            return functions[name](*args)
        if isinstance(node,ast.IfExp):return np.where(visit(node.test),visit(node.body),visit(node.orelse))
        if isinstance(node,ast.Compare):
            result=True;left=visit(node.left)
            ops={ast.Lt:np.less,ast.LtE:np.less_equal,ast.Gt:np.greater,ast.GtE:np.greater_equal,ast.Eq:np.equal,ast.NotEq:np.not_equal}
            for op,right in zip(node.ops,node.comparators):
                right=visit(right);result=np.logical_and(result,ops[type(op)](left,right));left=right
            return result
        if isinstance(node,ast.BoolOp):
            result=visit(node.values[0])
            for other in node.values[1:]:result=(np.logical_and if isinstance(node.op,ast.And) else np.logical_or)(result,visit(other))
            return result
        raise ValueError('Unsupported field expression')
    with np.errstate(all='ignore'):result=np.asarray(visit(expression.tree),dtype=float)
    if not np.all(np.isfinite(result)) or np.any(np.abs(result)>1e12):raise ValueError('Nonfinite field function result')
    return result

class Richards:
    def __init__(self,c):
        self.c=c;self.dx=c.width/c.nx;self.dz=c.depth/c.nz;self.volume=self.dx*self.dz
        self.retention=Expression(c.retention);self.conductivity=Expression(c.conductivity)
        self.h=np.full((c.nz,c.nx),c.initial_head,dtype=float)
        ids=np.arange(c.nx*c.nz).reshape(c.nz,c.nx)
        self.a=np.r_[ids[:,:-1].ravel(),ids[:-1,:].ravel()]
        self.b=np.r_[ids[:,1:].ravel(),ids[1:,:].ravel()]
        self.dist=np.r_[np.full(c.nz*(c.nx-1),self.dx),np.full((c.nz-1)*c.nx,self.dz)]
        self.face=np.r_[np.full(c.nz*(c.nx-1),self.dz),np.full((c.nz-1)*c.nx,self.dx)]
        self.gravity=np.r_[np.zeros(c.nz*(c.nx-1)),np.ones((c.nz-1)*c.nx)]
        self.bottom=ids[-1].ravel();self.theta=self.properties(self.h)[0]
        self.initial=float(self.theta.sum()*self.volume);self.inflow=self.et=self.drain=0.
        self.qx=np.zeros((c.nz,c.nx+1));self.qz=np.zeros((c.nz+1,c.nx));self.history=[]

    def properties(self,h):
        c=self.c
        values=dict(h=h,theta_r=c.theta_r,theta_s=c.theta_s,alpha=c.alpha,n=c.vg_n,ksat=c.ksat)
        theta=np.broadcast_to(field_expression(self.retention,values),np.shape(h)).copy()
        if np.any(theta<c.theta_r-1e-10) or np.any(theta>c.theta_s+1e-10):raise ValueError('Retention function outside residual/saturated bounds')
        se=np.clip((theta-c.theta_r)/(c.theta_s-c.theta_r),1e-12,1)
        k=np.broadcast_to(field_expression(self.conductivity,{**values,'Se':se}),np.shape(h))
        if np.any(k<0) or np.any(k>100):raise ValueError('Conductivity must be in [0,100] m/d')
        # Explicit elastic saturated storage. Concentration uses the same volume.
        return theta+c.specific_storage*np.maximum(h,0),k

    def residual(self,h,old,source,dt,jacobian=False):
        shape=h.shape;flat=h.ravel();theta,k=self.properties(h);k=k.ravel()
        a,b=self.a,self.b;ka,kb=k[a],k[b];den=np.maximum(ka+kb,1e-300)
        face_k=2*ka*kb/den;grad=self.gravity-(flat[b]-flat[a])/self.dist
        flux=face_k*grad*self.face
        residual=(theta.ravel()-old.ravel())*self.volume/dt-source.ravel()
        np.add.at(residual,a,flux);np.add.at(residual,b,-flux)
        if self.c.bottom_boundary=='free_drainage':residual[self.bottom]+=k[self.bottom]*self.dx
        if not jacobian:return residual,flux,theta,k
        # Do not average derivatives across h=0: VG conductivity has a sharp
        # one-sided slope at saturation. Crossing that corner stalls Newton.
        eps=np.minimum(1e-5*np.maximum(1,np.abs(h)),np.maximum(1e-9,np.abs(h)*1e-3))
        tp,kp=self.properties(h+eps);tm,km=self.properties(h-eps)
        capacity=((tp-tm)/(2*eps)).ravel();dk=((kp-km)/(2*eps)).ravel()
        if np.any(capacity< -1e-10):raise ValueError('Retention must be monotone in pressure head')
        fa=(2*kb**2/den**2*dk[a]*grad+face_k/self.dist)*self.face
        fb=(2*ka**2/den**2*dk[b]*grad-face_k/self.dist)*self.face
        diag=np.maximum(capacity,1e-12)*self.volume/dt
        if self.c.bottom_boundary=='free_drainage':diag[self.bottom]+=dk[self.bottom]*self.dx
        size=len(flat);idx=np.arange(size)
        matrix=coo_matrix((np.r_[diag,fa,fb,-fa,-fb],(np.r_[idx,a,a,b,b],np.r_[idx,a,b,a,b])),shape=(size,size)).tocsc()
        return residual,matrix

    def step(self,source,dt):
        old=self.theta.copy();h=self.h.copy()
        for iteration in range(80):
            residual,matrix=self.residual(h,old,source,dt,True)
            norm=float(np.max(np.abs(residual)))
            if norm<2e-11:break
            delta=spsolve(matrix,-residual).reshape(h.shape)
            if not np.all(np.isfinite(delta)):raise ValueError('Richards linear solve failed')
            factor=1.
            for _ in range(30):
                trial=h+factor*delta
                if np.max(np.abs(trial))<1e6 and np.max(np.abs(self.residual(trial,old,source,dt)[0]))<norm:
                    h=trial;break
                factor*=.5
            else:raise ValueError(f'Richards Newton line search failed (residual={norm:.3g}, h=[{h.min():.3g},{h.max():.3g}] m)')
        else:raise ValueError('Richards nonlinear convergence failed')
        residual,flux,theta,k=self.residual(h,old,source,dt)
        if abs(float(residual.sum())*dt)>2e-8:raise ValueError('Richards cell balance did not converge')
        qx=np.zeros_like(self.qx);qz=np.zeros_like(self.qz);split=self.c.nz*(self.c.nx-1)
        qx[:,1:-1]=flux[:split].reshape(self.c.nz,self.c.nx-1)/self.dz
        qz[1:-1]=flux[split:].reshape(self.c.nz-1,self.c.nx)/self.dx
        if self.c.bottom_boundary=='free_drainage':qz[-1]=k[self.bottom]
        return h,theta,qx,qz,iteration+1

    def snapshot(self):
        return dict(head_m=self.h.tolist(),water_content=self.theta.tolist(),qx_m_d=self.qx.tolist(),qz_m_d=self.qz.tolist(),
                    balance=dict(initial=self.initial,input=self.inflow,evapotranspiration=self.et,drainage=self.drain,stock=float(self.theta.sum()*self.volume),
                                 residual=self.initial+self.inflow-self.et-self.drain-float(self.theta.sum()*self.volume)),units='water volumes m³ per unit section width',history=self.history)
