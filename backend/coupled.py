"""Sequential water/solute coupling at every accepted implicit water substep."""
import math
import numpy as np
from .expressions import Expression
from .water import field_expression

def source_weights(c,dx,dz):
    edges=np.arange(c.nx+1)*dx
    w=np.diff([math.erf((x-c.width/2)/(math.sqrt(2)*c.source_sigma)) for x in edges]);w/=w.sum()
    shape=np.zeros((c.nz,c.nx));position=c.pipe_depth/dz-.5;lo=math.floor(position);f=position-lo
    for index,weight in ((lo,1-f),(lo+1,f)):shape[max(0,min(c.nz-1,index))]+=weight*w
    return shape

def transport(p,old_theta,new_theta,qx,qz,dt,source=None):
    """Upwind signed Darcy advection + theta-D dispersion; no salt in ET."""
    c=p.config;vol=p.dx*p.dz;escaped=0.;max_rate=0.;theta=np.minimum(old_theta,new_theta)
    # Conservative outgoing coefficient sets a positivity CFL, including diffusion.
    speed=np.hypot((qx[:,:-1]+qx[:,1:])/2,(qz[:-1]+qz[1:])/2)/theta
    dispersion=c.diffusivity+c.dispersivity*speed
    conduct=theta*dispersion
    gx=(conduct[:,:-1]+conduct[:,1:])/2*p.dz/p.dx
    gz=(conduct[:-1]+conduct[1:])/2*p.dx/p.dz
    fx=qx[:,1:-1]*p.dz;fz=qz[1:-1]*p.dx;bottom=qz[-1]*p.dx
    outgoing=np.zeros_like(theta)
    outgoing[:,:-1]+=np.maximum(fx,0)+gx;outgoing[:,1:]+=np.maximum(-fx,0)+gx
    outgoing[:-1]+=np.maximum(fz,0)+gz;outgoing[1:]+=np.maximum(-fz,0)+gz
    outgoing[-1]+=np.maximum(bottom,0)
    max_rate=float(np.max(outgoing/(theta*vol)))
    steps=max(1,math.ceil(dt*max_rate/.8))
    if steps>20000:raise ValueError('Coupled solute CFL exceeds 20000 substeps')
    for _ in range(steps):
        storage=old_theta+(new_theta-old_theta)*(_/steps)
        for species in (1,2):
            capacity=storage+(c.theta*(c.retardation-1) if species==1 else 0)
            concentration=p.mass[species]/(capacity*vol)
            x=(fx*np.where(fx>=0,concentration[:,:-1],concentration[:,1:])+gx*(concentration[:,:-1]-concentration[:,1:]))*dt/steps
            z=(fz*np.where(fz>=0,concentration[:-1],concentration[1:])+gz*(concentration[:-1]-concentration[1:]))*dt/steps
            loss=np.maximum(bottom,0)*concentration[-1]*dt/steps
            p.mass[species,:,:-1]-=x;p.mass[species,:,1:]+=x
            p.mass[species,:-1]-=z;p.mass[species,1:]+=z
            p.mass[species,-1]-=loss;escaped+=float(loss.sum())
        if source is not None:p.mass+=source*dt/steps
    return escaped,steps,float(speed.max()),float(dispersion.max())

def advance(p,row,area):
    c=p.config;water=p.water;vol=p.dx*p.dz
    if not math.isfinite(area) or area<=0:raise ValueError('Positive irrigation area required')
    required=('soil_org_in','soil_nh_in','temperature_c','season_activity','day')
    if any(k not in row or not math.isfinite(row[k]) for k in required):raise ValueError('Missing/nonfinite coupled driver')
    if not math.isfinite(row.get('soil_no_in',0.)) or row.get('soil_no_in',0.)<0:raise ValueError('Invalid nitrate source')
    if min(row['soil_org_in'],row['soil_nh_in'])<0:raise ValueError('Negative nitrogen source')
    boundary={key:Expression(getattr(c,key)) for key in ('pipe_water_expr','rain_expr','evaporation_expr','transpiration_expr')}
    values={k:expr.evaluate(row) for k,expr in boundary.items()}
    if any(v<0 or v>10000 for v in values.values()):raise ValueError('Water boundary must be between 0 and 10000 mm/d')
    shape=source_weights(c,p.dx,p.dz);amounts=np.array([row['soil_org_in'],row['soil_nh_in'],row.get('soil_no_in',0.)])*c.width/area
    pipe=values['pipe_water_expr']/1000*c.width;rain=values['rain_expr']/1000*c.width
    evaporation=values['evaporation_expr']/1000*c.width;transpiration=values['transpiration_expr']/1000*c.width
    from .plant_spatial import roots,limit_uptake
    root_access=roots(row,c,p.dz);root=root_access.copy()
    root=root/max(1,float(root.sum()))
    injection=pipe*shape;injection[0]+=rain/c.nx
    initial_stock=float(p.mass.sum());initial_water=float(water.theta.sum()*vol)
    daily=dict(input=float(amounts.sum()),input_no3=float(amounts[2]),uptake_capacity=0.,root_mineral_exposure=0.,hydrolysis=0.,nitrification=0.,denitrification=0.,uptake=0.,leach=0.,water_input=pipe+rain,water_et=0.,water_transpiration=0.,water_evaporation=0.,water_drainage=0.)
    elapsed=0.;dt=c.max_dt;count=nitrogen_steps=iterations=0;max_speed=max_disp=0.
    while elapsed<1-1e-12:
        dt=min(dt,1-elapsed);old_theta=water.theta.copy()
        # Water-only removal limited locally to remaining extractable water.
        requested=transpiration*root;requested[0]+=evaporation/c.nx
        available=np.maximum(0,water.theta-c.theta_r-1e-5)*vol
        stress=field_expression(Expression(c.water_stress),dict(water_content=water.theta,wilting_theta=c.wilting_theta,field_capacity=c.field_capacity,h=water.h))
        if np.any(stress<0) or np.any(stress>1):raise ValueError('Water stress function must return values in [0,1]')
        sink=np.minimum(requested*stress,available/max(dt,1e-12)*.5)
        trans_sink=np.divide(transpiration*root,requested,out=np.zeros_like(root),where=requested>0)*sink
        try:h,theta,qx,qz,it=water.step(injection-sink,dt)
        except ValueError as exc:
            dt*=.5
            if dt<1e-5:raise ValueError('Richards cannot converge at minimum time step; day rolled back: '+str(exc)) from exc
            continue
        # Solute substeps use the minimum endpoint storage, a conservative CFL
        # bound even while the implicit water step dries a cell.
        loss,ns,speed,disp=transport(p,old_theta,theta,qx,qz,dt,amounts[:,None,None]*shape)
        daily['leach']+=loss;nitrogen_steps+=ns;max_speed=max(max_speed,speed);max_disp=max(max_disp,disp)
        context={**row,'water_content':theta,'water_saturation':np.clip((theta-c.theta_r)/(c.theta_s-c.theta_r),0,1)}
        for stage in c.reaction_order.split(','):
            rates=field_expression(p.rates[stage],context)
            if np.any(rates<0) or np.any(rates>100):raise ValueError('Reaction rates must be in [0,100] /d')
            factor=-np.expm1(-rates*dt)
            if stage=='hydrolysis':
                mass=p.mass[0]*factor;p.mass[0]-=mass;p.mass[1]+=mass
            elif stage=='nitrification':
                mass=p.mass[1]*factor;p.mass[1]-=mass;p.mass[2]+=mass
            elif stage=='denitrification':mass=p.mass[2]*factor;p.mass[2]-=mass
            else:
                mass=p.mass[1:]*factor*root_access;daily['uptake_capacity']+=float(mass.sum());daily['root_mineral_exposure']+=float((p.mass[1:]*root_access).sum())*dt;caprow=row
                if row.get('_bidirectional'):
                    caprow={**row,'n_demand':row['n_demand']*min(1.,(daily['water_transpiration']+float(trans_sink.sum())*dt)/max(transpiration,1e-12)) if transpiration>1e-12 else row['n_demand']}
                mass=limit_uptake(mass,caprow,c.width/area,daily['uptake']);p.mass[1:]-=mass
            daily[stage]+=float(mass.sum())
        water.h=h;water.theta=theta;water.qx=qx;water.qz=qz
        daily['water_transpiration']+=float(trans_sink.sum())*dt;daily['water_evaporation']+=float((sink-trans_sink).sum())*dt
        daily['water_et']+=float(sink.sum()*dt);daily['water_drainage']+=float(qz[-1].sum()*p.dx*dt)
        elapsed+=dt;count+=1;iterations+=it;dt=min(c.max_dt,dt*1.4)
        if count>10000:raise ValueError('Too many Richards time steps')
    p.total_in+=daily['input'];p.gas+=daily['denitrification'];p.uptake+=daily['uptake'];p.leach+=daily['leach']
    water.inflow+=daily['water_input'];water.et+=daily['water_et'];water.drain+=daily['water_drainage']
    stock=float(p.mass.sum());water_stock=float(water.theta.sum()*vol)
    residual=initial_stock+daily['input']-stock-daily['denitrification']-daily['uptake']-daily['leach']
    water_residual=initial_water+daily['water_input']-daily['water_et']-daily['water_drainage']-water_stock
    if not np.all(np.isfinite(p.mass)) or p.mass.min()<-1e-10 or abs(residual)>1e-8*max(1,p.total_in):raise ValueError('Coupled nitrogen balance/positivity failed')
    if abs(water_residual)>2e-7:raise ValueError('Coupled water balance failed')
    record=dict(day=row['day'],**daily,stock=stock,residual=residual,water_stock=water_stock,water_residual=water_residual,
                velocity=max_speed,diffusion=max_disp,substeps=nitrogen_steps,water_steps=count,newton_iterations=iterations,
                retention=float(water.theta.mean()),conductivity=float(water.properties(water.h)[1].mean()),water_boundary=pipe+rain,water_stress=float(np.mean(stress)),
                organic=float(p.mass[0].sum()),ammonium=float(p.mass[1].sum()),nitrate=float(p.mass[2].sum()))
    p.trace=record;p.history.append(record);water.history.append({k:v for k,v in record.items() if k.startswith('water_') or k in ('day','retention','conductivity','velocity')})
    deps=set(required)|{'soil_no_in'}|set.union(*(expr.dependencies for expr in boundary.values()))
    p.drivers={k:row[k] for k in deps if k in row};p.drivers['area']=area
    return record
