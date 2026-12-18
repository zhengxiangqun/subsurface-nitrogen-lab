"""Conservative 2-D finite-volume nitrogen transport in a vertical soil section.

Richards-coupled default; archived prescribed-flow cases remain reproducible.
Mass is g N per cell (unit out-of-plane width); NH4 includes sorbed mass.
"""
from __future__ import annotations
import copy, math
from dataclasses import dataclass,asdict
import numpy as np
from .expressions import Expression
from .water import Richards,RETENTION,CONDUCTIVITY

@dataclass
class Config:
    feedback_mode:int=0
    feedback_canopy:str='min(canopy_potential,max(crop_min_canopy,st_canopy+(canopy_potential-st_canopy)*st_growth_factor))'
    feedback_root:str='min(root_potential,max(crop_root_initial,st_root_depth+max(0,root_potential-st_root_depth)*st_growth_factor))'
    feedback_irrigation:str='max(0,target_storage_mm-root_storage_mm-rain_mm*p_irrigation_rain_credit+irrigation_pet)'
    flow_mode:str='richards'
    theta_r:float=.078
    theta_s:float=.43
    alpha:float=3.6
    vg_n:float=1.56
    ksat:float=.2496
    initial_head:float=-1.0
    specific_storage:float=1e-5
    max_dt:float=.1
    wilting_theta:float=.12
    field_capacity:float=.30
    water_stress:str='clamp((water_content-wilting_theta)/(field_capacity-wilting_theta),0,1)'
    bottom_boundary:str='free_drainage'
    retention:str=RETENTION
    conductivity:str=CONDUCTIVITY
    pipe_water_expr:str='soil_water_mm'
    rain_expr:str='rain_mm'
    evaporation_expr:str='soil_evap'
    transpiration_expr:str='pot_trans'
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
        from .feedback import RULES,PINS
        if type(self.feedback_mode) is not int or self.feedback_mode not in (0,1):raise ValueError("Feedback mode must be 0 or 1")
        if self.feedback_mode and self.flow_mode!="richards":raise ValueError("Feedback requires Richards flow")
        for key in RULES:
            if not Expression(getattr(self,key)).dependencies<=(PINS-{'target_storage_mm','root_storage_mm','rain_mm','p_irrigation_rain_credit','irrigation_pet'} if key!='feedback_irrigation' else {'target_storage_mm','root_storage_mm','rain_mm','p_irrigation_rain_credit','irrigation_pet'}):raise ValueError("Unknown feedback function input")
        if self.flow_mode not in ('richards','prescribed'):raise ValueError('Unknown water solver')
        if self.bottom_boundary not in ('free_drainage','closed'):raise ValueError('Unknown bottom boundary')
        bounds={'theta_r':(0,.5),'theta_s':(.05,.8),'alpha':(.01,100),'vg_n':(1.05,5),'ksat':(1e-6,10),'initial_head':(-1000,0),'specific_storage':(1e-8,.01),'max_dt':(.001,.25)}
        for key,(low,high) in bounds.items():
            v=getattr(self,key)
            if type(v) not in (int,float) or not math.isfinite(v) or not low<=v<=high:raise ValueError('Invalid hydraulic parameter: '+key)
        if self.theta_r>=self.theta_s:raise ValueError('theta_r must be smaller than theta_s')
        if not all(type(v) in (int,float) and math.isfinite(v) for v in (self.wilting_theta,self.field_capacity)) or not self.theta_r<self.wilting_theta<self.field_capacity<self.theta_s:raise ValueError('Require theta_r < wilting_theta < field_capacity < theta_s')
        if not Expression(self.water_stress).dependencies <= {'water_content','wilting_theta','field_capacity','h'}:raise ValueError('Unknown water stress input')
        for key in ('retention','conductivity'):
            if not Expression(getattr(self,key)).dependencies <= {'h','theta_r','theta_s','alpha','n','ksat','Se'}-({'Se'} if key=='retention' else set()):raise ValueError('Unknown hydraulic function input')
        for key in ('pipe_water_expr','rain_expr','evaporation_expr','transpiration_expr'):
            if not Expression(getattr(self,key)).dependencies <= {'soil_water_mm','rain_mm','soil_evap','pot_trans','day','pet_mm','q_l_d','extra_water_l_d','p_area'}:raise ValueError('Unknown water boundary input')
        limits={'width':(.5,20),'depth':(.5,10),'theta':(.05,.7),'diffusivity':(0,.2),'dispersivity':(0,1),'retardation':(1,100),'pipe_depth':(0,self.depth),'source_sigma':(.01,self.width),'root_depth':(0,self.depth)}
        for key,(low,high) in limits.items():
            v=getattr(self,key)
            if type(v) not in (int,float) or not math.isfinite(v) or not low<=v<=high:raise ValueError('Invalid spatial parameter: '+key)
        for key in ('nx','nz'):
            if type(getattr(self,key)) is not int or not 8<=getattr(self,key)<=100:raise ValueError('Grid size must be an integer from 8 to 100')
        for name in ('hydrolysis','nitrification','denitrification','uptake'):
            expr=Expression(getattr(self,name))
            if not expr.dependencies <= {'temperature_c','season_activity','day','water_content','water_saturation'}:raise ValueError('Unknown reaction function input')
        if not isinstance(self.reaction_order,str) or sorted(self.reaction_order.split(','))!=['denitrification','hydrolysis','nitrification','uptake']:
            raise ValueError('reaction_order must contain each of hydrolysis,nitrification,denitrification,uptake exactly once')
        return self

class Plume:
    def __init__(self,config=None):
        self.config=(config or Config()).validate()
        c=self.config;self.dx=c.width/c.nx;self.dz=c.depth/c.nz
        self.mass=np.zeros((3,c.nz,c.nx),dtype=float)
        self.total_in=self.gas=self.uptake=self.leach=0.
        self.plant_managed=False;self.plant_n=self.plant_seed=self.harvest_export=self.plant_residue=0.
        self.history=[];self.trace={}
        self.drivers={}
        self.rates={k:Expression(getattr(c,k)) for k in ('hydrolysis','nitrification','denitrification','uptake')}
        self.water=Richards(c) if c.flow_mode=='richards' else None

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
        old.update({k:getattr(self,k) for k in ('plant_managed','plant_n','plant_seed','harvest_export','plant_residue')})
        if self.water:old['water']=copy.deepcopy(self.water)
        length=len(self.history)
        try:
            from .plant_spatial import managed,advance as plant_advance
            return plant_advance(self,row,area,self._advance) if managed(row) else self._advance(row,area)
        except Exception:
            self.__dict__.update(old);del self.history[length:];raise

    def _advance(self,row,area):
        if self.water:
            from .coupled import advance
            return advance(self,row,area)
        c=self.config
        if not math.isfinite(area) or area<=0:raise ValueError('Positive irrigation area required')
        required=('soil_org_in','soil_nh_in','bottom_drain','temperature_c','season_activity','day')
        if any(k not in row or not math.isfinite(row[k]) for k in required):raise ValueError('Missing/nonfinite spatial driver')
        if not math.isfinite(row.get('soil_no_in',0.)) or row.get('soil_no_in',0.)<0:raise ValueError('Invalid nitrate source')
        if min(row['soil_org_in'],row['soil_nh_in'],row['bottom_drain'])<0:raise ValueError('Negative spatial inflow or drainage')
        scale=c.width/area
        amounts=np.array([row['soil_org_in'],row['soil_nh_in'],row.get('soil_no_in',0.)])*scale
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
        from .plant_spatial import roots,limit_uptake
        root=roots(row,c,self.dz)
        hydro=nitri=denit=uptaken=escaped=0.;capacity=exposure=0.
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
                    u=self.mass[1:]*root*(-math.expm1(-rates[stage]*dt));capacity+=float(u.sum());exposure+=float((self.mass[1:]*root).sum())*dt;u=limit_uptake(u,row,scale,uptaken);self.mass[1:]-=u;uptaken+=float(u.sum())
        self.gas+=denit;self.uptake+=uptaken;self.leach+=escaped
        if not np.all(np.isfinite(self.mass)) or self.mass.min() < -1e-10:raise ValueError('Spatial nonnegative/finite check failed')
        stock=float(self.mass.sum())
        residual=before+amounts.sum()-stock-(self.gas+self.uptake+self.leach-old_loss)
        if abs(residual)>1e-8*max(1,self.total_in):raise ValueError('Spatial mass balance failed')
        record=dict(day=row['day'],input=float(amounts.sum()),input_no3=float(amounts[2]),uptake_capacity=capacity,root_mineral_exposure=exposure,hydrolysis=hydro,nitrification=nitri,denitrification=denit,uptake=uptaken,leach=escaped,stock=stock,residual=float(residual),velocity=velocity,diffusion=diffusion,substeps=steps,organic=float(self.mass[0].sum()),ammonium=float(self.mass[1].sum()),nitrate=float(self.mass[2].sum()))
        self.trace=record;self.history.append(record)
        self.drivers={k:row[k] for k in required};self.drivers.update(area=area,soil_no_in=row.get('soil_no_in',0.))
        return record

    def snapshot(self):
        c=self.config
        # g / m³ equals mg/L. NH4 concentration is aqueous mass / pore volume.
        theta=self.water.theta if self.water else c.theta
        concentration=self.mass/(theta*self.dx*self.dz)
        # Fixed linear sorption capacity, referenced to the declared theta.
        concentration[1]=self.mass[1]/((theta+c.theta*(c.retardation-1))*self.dx*self.dz) if self.water else concentration[1]/c.retardation
        balance=dict(input=self.total_in,stock=float(self.mass.sum()),gas=self.gas,uptake=self.uptake,leach=self.leach,residual=self.total_in-float(self.mass.sum())-self.gas-self.uptake-self.leach)
        if self.plant_managed:
            balance.update(input=self.total_in+self.plant_seed,stock=float(self.mass.sum())+self.plant_n,soil_stock=float(self.mass.sum()),plant_stock=self.plant_n,harvest=self.harvest_export,plant_input=self.plant_seed,residue_returned=self.plant_residue,residual=self.total_in+self.plant_seed-float(self.mass.sum())-self.plant_n-self.gas-self.harvest_export-self.leach)
        return dict(config=asdict(c),drivers=self.drivers,rate_dependencies={key:sorted(expr.dependencies) for key,expr in self.rates.items()},day=len(self.history),concentration_mg_l=concentration.tolist(),trace=self.trace,history=self.history,
                    balance=balance,
                    water=self.water.snapshot() if self.water else None,
                    hydraulic_dependencies={key:sorted(Expression(getattr(c,key)).dependencies) for key in ('retention','conductivity','water_stress','pipe_water_expr','rain_expr','evaporation_expr','transpiration_expr')},
                    scope=('2-D mixed Richards + conservative nitrogen flux coupling; one-way hydraulic coupling, separate downstream soil control volume' if self.water else 'Archived prescribed-flow diagnostic branch'))
