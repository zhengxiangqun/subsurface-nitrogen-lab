"""Conservative 2-D finite-volume nitrogen transport in a vertical soil section.

Prescribed steady water content and downward pore velocity, not a Richards solver.
Mass is g N per cell (unit out-of-plane width); NH4 includes sorbed mass.
"""
from __future__ import annotations
import copy, math
from dataclasses import dataclass,asdict
import numpy as np
from .expressions import Expression

@dataclass
class Config:
    width:float=4.
    depth:float=2.4
    nx:int=40
    nz:int=24
    theta:float=.3
    pipe_depth:float=.3
    source_sigma:float=.12
    diffusivity:float=.003
    dispersivity:float=.05
    retardation:float=3.
    root_depth:float=.6
    hydrolysis:str='0.02*2**((temperature_c-20)/10)'
    nitrification:str='0.04*2**((temperature_c-20)/10)'
    denitrification:str='0.006*2**((temperature_c-20)/10)'
    uptake:str='0.01*max(0,season_activity)'
    reaction_order:str='hydrolysis,nitrification,denitrification,uptake'

    def validate(self):
        limits={'width':(.5,20),'depth':(.5,10),'theta':(.05,.7),'diffusivity':(0,.2),'dispersivity':(0,1),'retardation':(1,100),'pipe_depth':(0,self.depth),'source_sigma':(.01,self.width),'root_depth':(0,self.depth)}
        for key,(low,high) in limits.items():
            v=getattr(self,key)
            if type(v) not in (int,float) or not math.isfinite(v) or not low<=v<=high:raise ValueError('Invalid spatial parameter: '+key)
        for key in ('nx','nz'):
            if type(getattr(self,key)) is not int or not 8<=getattr(self,key)<=100:raise ValueError('Grid size must be an integer from 8 to 100')
        for name in ('hydrolysis','nitrification','denitrification','uptake'):
            expr=Expression(getattr(self,name))
            if not expr.dependencies <= {'temperature_c','season_activity','day'}:raise ValueError('Rate expressions accept temperature_c, season_activity and day only')
        if not isinstance(self.reaction_order,str) or sorted(self.reaction_order.split(','))!=['denitrification','hydrolysis','nitrification','uptake']:
            raise ValueError('reaction_order must contain each of hydrolysis,nitrification,denitrification,uptake exactly once')
        return self

class Plume:
    def __init__(self,config=None):
        self.config=(config or Config()).validate()
        c=self.config;self.dx=c.width/c.nx;self.dz=c.depth/c.nz
        self.mass=np.zeros((3,c.nz,c.nx),dtype=float)
        self.total_in=self.gas=self.uptake=self.leach=0.
        self.history=[];self.trace={}
        self.drivers={}
        self.rates={k:Expression(getattr(c,k)) for k in ('hydrolysis','nitrification','denitrification','uptake')}

    def transport(self,mass,velocity,diffusion,dt):
        """Closed sides/top; no diffusive bottom flux; downward advective outflow."""
        out=mass.copy()
        fx=diffusion*dt/self.dx**2*(mass[:,:-1]-mass[:,1:])
        out[:,:-1]-=fx;out[:,1:]+=fx
        fz=diffusion*dt/self.dz**2*(mass[:-1,:]-mass[1:,:])
        out[:-1,:]-=fz;out[1:,:]+=fz
        adv=velocity*dt/self.dz*mass
        out-=adv;out[1:,:]+=adv[:-1,:]
        return out,float(adv[-1,:].sum())

    def advance(self,row,area):
        """One process-model day feeds one spatial day. Transactional on failure."""
        # Only mutable numerical state belongs to the transaction. Copying all
        # previous history and compiled expression trees makes long runs quadratic.
        old=dict(mass=self.mass.copy(),total_in=self.total_in,gas=self.gas,uptake=self.uptake,leach=self.leach,trace=self.trace,drivers=self.drivers)
        length=len(self.history)
        try:return self._advance(row,area)
        except Exception:
            self.__dict__.update(old);del self.history[length:];raise

    def _advance(self,row,area):
        c=self.config
        if not math.isfinite(area) or area<=0:raise ValueError('Positive irrigation area required')
        required=('soil_org_in','soil_nh_in','bottom_drain','temperature_c','season_activity','day')
        if any(k not in row or not math.isfinite(row[k]) for k in required):raise ValueError('Missing/nonfinite spatial driver')
        if min(row['soil_org_in'],row['soil_nh_in'],row['bottom_drain'])<0:raise ValueError('Negative spatial inflow or drainage')
        scale=c.width/area
        amounts=np.array([row['soil_org_in'],row['soil_nh_in'],0.])*scale
        edges=np.arange(c.nx+1)*self.dx
        cdf=np.array([math.erf((x-c.width/2)/(math.sqrt(2)*c.source_sigma)) for x in edges])
        weights=np.diff(cdf);weights/=weights.sum()
        position=c.pipe_depth/self.dz-.5;lo=math.floor(position);fraction=position-lo
        before=float(self.mass.sum());old_loss=self.gas+self.uptake+self.leach
        for index,weight in ((lo,1-fraction),(lo+1,fraction)):
            self.mass[:,max(0,min(c.nz-1,index)),:]+=amounts[:,None]*weights*weight
        self.total_in+=float(amounts.sum())
        velocity=row['bottom_drain']/1000/c.theta
        diffusion=c.diffusivity+c.dispersivity*velocity
        rate=velocity/self.dz+2*diffusion*(1/self.dx**2+1/self.dz**2)
        steps=max(1,math.ceil(rate/.85));dt=1/steps
        if steps>20000:raise ValueError('CFL substeps exceed 20000; reduce flow or refine settings')
        rates={k:v.evaluate(row) for k,v in self.rates.items()}
        if any(not 0<=v<=100 for v in rates.values()):raise ValueError('Reaction rates must be finite and between 0 and 100 /d')
        root=((np.arange(c.nz)+.5)*self.dz<c.root_depth)[:,None]
        hydro=nitri=denit=uptaken=escaped=0.
        for _ in range(steps):
            for species,retardation in ((1,c.retardation),(2,1.)):
                self.mass[species],loss=self.transport(self.mass[species],velocity/retardation,diffusion/retardation,dt)
                escaped+=loss
            for stage in c.reaction_order.split(','):
                if stage=='hydrolysis':
                    h=self.mass[0]*(-math.expm1(-rates[stage]*dt));self.mass[0]-=h;self.mass[1]+=h;hydro+=float(h.sum())
                elif stage=='nitrification':
                    n=self.mass[1]*(-math.expm1(-rates[stage]*dt));self.mass[1]-=n;self.mass[2]+=n;nitri+=float(n.sum())
                elif stage=='denitrification':
                    d=self.mass[2]*(-math.expm1(-rates[stage]*dt));self.mass[2]-=d;denit+=float(d.sum())
                else:
                    u=self.mass[1:]*root*(-math.expm1(-rates[stage]*dt));self.mass[1:]-=u;uptaken+=float(u.sum())
        self.gas+=denit;self.uptake+=uptaken;self.leach+=escaped
        if not np.all(np.isfinite(self.mass)) or self.mass.min() < -1e-10:raise ValueError('Spatial nonnegative/finite check failed')
        stock=float(self.mass.sum())
        residual=before+amounts.sum()-stock-(self.gas+self.uptake+self.leach-old_loss)
        if abs(residual)>1e-8*max(1,self.total_in):raise ValueError('Spatial mass balance failed')
        record=dict(day=row['day'],input=float(amounts.sum()),hydrolysis=hydro,nitrification=nitri,denitrification=denit,uptake=uptaken,leach=escaped,stock=stock,residual=float(residual),velocity=velocity,diffusion=diffusion,substeps=steps,organic=float(self.mass[0].sum()),ammonium=float(self.mass[1].sum()),nitrate=float(self.mass[2].sum()))
        self.trace=record;self.history.append(record)
        self.drivers={k:row[k] for k in required};self.drivers['area']=area
        return record

    def snapshot(self):
        c=self.config
        # g / m³ equals mg/L. NH4 concentration is aqueous mass / pore volume.
        concentration=self.mass/(c.theta*self.dx*self.dz)
        concentration[1]/=c.retardation
        return dict(config=asdict(c),drivers=self.drivers,rate_dependencies={key:sorted(expr.dependencies) for key,expr in self.rates.items()},day=len(self.history),concentration_mg_l=concentration.tolist(),trace=self.trace,history=self.history,
                    balance=dict(input=self.total_in,stock=float(self.mass.sum()),gas=self.gas,uptake=self.uptake,leach=self.leach,residual=self.total_in-float(self.mass.sum())-self.gas-self.uptake-self.leach),
                    scope='Downstream diagnostic branch: same effluent and clock, separate soil control volume; prescribed flow, not coupled Richards physics')
