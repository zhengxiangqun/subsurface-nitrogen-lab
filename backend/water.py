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
    functions=dict(floor=np.floor,exp=np.exp,log=np.log,sqrt=np.sqrt,sin=np.sin,cos=np.cos,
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
        if c.retention==RETENTION and c.conductivity==CONDUCTIVITY:
            # Algebraically identical default VG/Mualem law, evaluated directly
            # from head so theta subtraction does not destroy near-saturated Se.
            m=1-1/c.vg_n; a=(c.alpha*np.maximum(-h,0))**c.vg_n
            with np.errstate(divide='ignore',over='ignore'):
                bracket=-np.expm1(-m*np.log1p(1/a))
            stable=c.ksat*np.exp(-.5*m*np.log1p(a))*bracket**2
            k=np.where(se>1e-12,stable,k)
        if np.any(k<0) or np.any(k>100):raise ValueError('Conductivity must be in [0,100] m/d')
        # Explicit elastic saturated storage. Concentration uses the same volume.
        return theta+c.specific_storage*np.maximum(h,0),k

    def residual(self,h,old,source,dt,jacobian=False):
        shape=h.shape;flat=h.ravel();theta,k=self.properties(h);k=k.ravel()
        a,b=self.a,self.b;ka,kb=k[a],k[b]
        # Upstream mobility TPFA (Bassetto et al., 2021, doi:10.1051/m2an/2021047).
        # z is downward: positive gravity-head gradient means a is upstream.
        # Harmonic averaging of state-dependent K can give negative diagonal
        # derivatives at a sharp wetting front. Upwinding restores monotone
        # face fluxes for monotone constitutive laws, without changing the PDE.
        grad=self.gravity-(flat[b]-flat[a])/self.dist
        upstream=grad>=0;face_k=np.where(upstream,ka,kb)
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
        if self.c.retention==RETENTION:
            # Exact one-sided derivatives avoid finite-difference averaging of
            # the Mualem cusp K'(h) ~ |h|^(n-2) as h approaches zero from below.
            c=self.c;m=1-1/c.vg_n;dry=h<0
            x=np.where(dry,np.maximum(-h,1e-100),1.)
            vg=(c.alpha*x)**c.vg_n
            slope=m*c.vg_n/(x*(1+vg))
            cap=(c.theta_s-c.theta_r)*np.exp(-m*np.log1p(vg))*vg*slope
            capacity=np.where(dry,cap,c.specific_storage).ravel()
            if c.conductivity==CONDUCTIVITY:
                with np.errstate(divide='ignore',over='ignore'):
                    log_b=-m*np.log1p(1/vg)
                bvg=np.exp(log_b);bracket=-np.expm1(log_b);fvg=np.exp(-.5*m*np.log1p(vg))
                derivative=c.ksat*fvg*slope*(.5*vg*bracket**2+2*bvg*bracket)
                exact=np.where(dry,derivative,0).ravel()
                # Keep the existing dry Se floor consistent with properties.
                se=(self.properties(h)[0]-c.specific_storage*np.maximum(h,0)-c.theta_r)/(c.theta_s-c.theta_r)
                dk=np.where(se.ravel()>1e-12,exact,dk)
        if np.any(capacity< -1e-10):raise ValueError('Retention must be monotone in pressure head')
        fa=(np.where(upstream,dk[a]*grad,0)+face_k/self.dist)*self.face
        fb=(np.where(upstream,0,dk[b]*grad)-face_k/self.dist)*self.face
        diag=np.maximum(capacity,1e-12)*self.volume/dt
        if self.c.bottom_boundary=='free_drainage':diag[self.bottom]+=dk[self.bottom]*self.dx
        size=len(flat);idx=np.arange(size)
        matrix=coo_matrix((np.r_[diag,fa,fb,-fa,-fb],(np.r_[idx,a,a,b,b],np.r_[idx,a,b,a,b])),shape=(size,size)).tocsc()
        return residual,matrix

    def step(self,source,dt):
        # No tentative state is committed by either solve. A failed day remains
        # atomic in Plume.advance. All attempts count toward reported work.
        effort=[0]
        try:return self._solve(source,dt,False,effort)
        except ValueError:
            if not (self.c.retention==RETENTION and self.c.conductivity==CONDUCTIVITY and self.c.vg_n<2):raise
            # K'(h) is singular at saturation for 1<n<2. u=-|h|^(n-1)
            # regularizes that cusp; the residual and acceptance tests do not
            # change. This is a solver variable, never a modified VG exponent.
            return self._solve(source,dt,True,effort)

    def _solve(self,source,dt,coordinate,effort):
        old=self.theta.copy();power=1/(self.c.vg_n-1)
        def decode(u):
            if not coordinate:return u
            with np.errstate(over='ignore',invalid='ignore'):
                return np.where(u<0,-np.maximum(-u,0)**power,u)
        u=np.where(self.h<0,-np.maximum(-self.h,0)**(1/power),self.h) if coordinate else self.h.copy()
        for iteration in range(200 if coordinate else 80):
            effort[0]+=1;h=decode(u)
            if coordinate:
                residual,_,theta,k=self.residual(h,old,source,dt)
                if np.max(np.abs(residual))<2e-11:break
                eps=1e-7*np.maximum(1,np.abs(u));direction=np.where(u<0,-1.,1.)
                tp,kp=self.properties(decode(u+direction*eps))
                capacity=((tp-theta)/(direction*eps)).ravel()
                dk=((kp-k.reshape(h.shape))/(direction*eps)).ravel()
                dh=np.where(u<0,power*np.maximum(-u,1e-100)**(power-1),1.).ravel()
                a,b=self.a,self.b;ka,kb=k[a],k[b]
                grad=self.gravity-(h.ravel()[b]-h.ravel()[a])/self.dist
                upstream=grad>=0;face_k=np.where(upstream,ka,kb)
                fa=(np.where(upstream,dk[a]*grad,0)+face_k/self.dist*dh[a])*self.face
                fb=(np.where(upstream,0,dk[b]*grad)-face_k/self.dist*dh[b])*self.face
                diag=np.maximum(capacity,1e-15)*self.volume/dt
                if self.c.bottom_boundary=='free_drainage':diag[self.bottom]+=dk[self.bottom]*self.dx
                ids=np.arange(h.size)
                matrix=coo_matrix((np.r_[diag,fa,fb,-fa,-fb],(np.r_[ids,a,a,b,b],np.r_[ids,a,b,a,b])),shape=(h.size,h.size)).tocsc()
            else:
                residual,matrix=self.residual(h,old,source,dt,True)
            norm=float(np.max(np.abs(residual)))
            if norm<2e-11:break
            delta=spsolve(matrix,-residual).reshape(h.shape)
            if not np.all(np.isfinite(delta)):raise ValueError('Richards linear solve failed')
            factor=1.
            for _ in range(40 if coordinate else 30):
                trial=u+factor*delta;head=decode(trial)
                # Low-n dry soil can legitimately require |h|>1e6 while theta
                # is still above wilting content. Do not clip the solution.
                bound=1e100 if coordinate else 1e6
                if np.all(np.isfinite(head)) and np.max(np.abs(head))<bound:
                    candidate=self.residual(head,old,source,dt)[0]
                    if np.max(np.abs(candidate))<norm:u=trial;break
                factor*=.5
            else:raise ValueError(f'Richards Newton line search failed (residual={norm:.3g}, h=[{h.min():.3g},{h.max():.3g}] m)')
        else:raise ValueError('Richards nonlinear convergence failed')
        residual,flux,theta,k=self.residual(h,old,source,dt)
        if np.max(np.abs(residual))>=2e-11 or abs(float(residual.sum())*dt)>2e-8:raise ValueError('Richards cell balance did not converge')
        qx=np.zeros_like(self.qx);qz=np.zeros_like(self.qz);split=self.c.nz*(self.c.nx-1)
        qx[:,1:-1]=flux[:split].reshape(self.c.nz,self.c.nx-1)/self.dz
        qz[1:-1]=flux[split:].reshape(self.c.nz-1,self.c.nx)/self.dx
        if self.c.bottom_boundary=='free_drainage':qz[-1]=k[self.bottom]
        return h,theta,qx,qz,effort[0]

    def snapshot(self):
        return dict(head_m=self.h.tolist(),water_content=self.theta.tolist(),qx_m_d=self.qx.tolist(),qz_m_d=self.qz.tolist(),
                    balance=dict(initial=self.initial,input=self.inflow,evapotranspiration=self.et,drainage=self.drain,stock=float(self.theta.sum()*self.volume),
                                 residual=self.initial+self.inflow-self.et-self.drain-float(self.theta.sum()*self.volume)),units='water volumes m³ per unit section width',history=self.history)
