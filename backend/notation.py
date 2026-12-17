"""Traditional mathematical notation from the SAME validated calculation AST.

Presentation only: no evaluation, algebraic simplification, or state mutation.
Descriptive model equations are explicitly distinguished from executable ones.
"""
import ast
import re
from functools import lru_cache
from .expressions import Expression

def roman(text):
    return r'\mathrm{'+text.replace('_',r'\_')+'}'

# Small, explicit scientific aliases; remaining names retain identifiable stems.
SYMBOLS={
 'temperature_c':'T','rain_mm':'P','pet_mm':r'ET_0','q_l_d':'Q',
 'extra_water_l_d':r'Q_{\mathrm{add}}','tn_mg_l':r'C_{\mathrm{TN}}','cod_mg_l':r'C_{\mathrm{COD}}',
 'p_area':'A','area':'A','width':'L_x','depth':'L_z','h':'h','n':'n','vg_n':'n',
 'p_theta_r':r'\theta_r','p_theta_s':r'\theta_s','p_theta_fc':r'\theta_{\mathrm{FC}}','p_theta_wp':r'\theta_{\mathrm{WP}}',
 'theta_r':r'\theta_r','theta_s':r'\theta_s','theta':r'\theta_{\mathrm{ref}}',
 'water_content':r'\theta_e','theta_vg':r'\theta','conductivity_value':'K','stress_factor':'f_W','water_saturation':'S_e','Se':'S_e','se':'S_e',
 'p_vg_n':'n','vg_m':'m','p_soil_depth':'Z','p_ks':r'K_s','ksat':r'K_s',
 'alpha':r'\alpha','specific_storage':'S_s','diffusivity':'D_0','dispersivity':r'\alpha_L',
 'retardation':'R','root_depth':'Z_r','pipe_depth':'z_p','source_sigma':r'\sigma_x',
 'initial_head':'h_0','max_dt':r'\Delta t_{\max}','wilting_theta':r'\theta_{\mathrm{WP}}',
 'field_capacity':r'\theta_{\mathrm{FC}}','pi':r'\pi','day':'d',
 'soil_water_mm':'I','soil_org_in':r'M_{\mathrm{org,in}}','soil_nh_in':r'M_{\mathrm{NH_4,in}}',
 'bottom_drain':'D','soil_evap':r'E_{\mathrm{pot}}','pot_trans':r'T_{\mathrm{pot}}',
 'actual_evap':r'E_{\mathrm{act}}','actual_trans':r'T_{\mathrm{act}}',
 'water_new':r'W^{t+1}','st_soil_water':r'W^t',
}

def symbol(name):
    if name in SYMBOLS:return SYMBOLS[name]
    if not isinstance(name,str) or not re.fullmatch(r'[A-Za-z][A-Za-z0-9_]{0,127}',name):raise ValueError('Invalid formula variable name')
    if '_' not in name:return name if len(name)==1 else roman(name)
    stem,*suffix=name.split('_')
    return roman(stem)+'_{'+r',\,'.join(roman(s) for s in suffix)+'}'

class Printer:
    def __init__(self,symbols=None):self.symbols=symbols or {}
    def visit(self,node):
        if isinstance(node,ast.Constant):
            value=repr(node.value)
            if 'e' in value.lower():
                a,b=value.lower().split('e');return a+r'\times 10^{'+str(int(b))+'}'
            return value
        if isinstance(node,ast.Name):return self.symbols.get(node.id) or symbol(node.id)
        if isinstance(node,ast.UnaryOp):return ('-' if isinstance(node.op,ast.USub) else '+')+self.group(node.operand,7)
        if isinstance(node,ast.BinOp):
            a,b=node.left,node.right
            if isinstance(node.op,ast.Div):return r'\frac{'+self.visit(a)+'}{'+self.visit(b)+'}'
            if isinstance(node.op,ast.Pow):return self.group(a,9)+'^{'+self.visit(b)+'}'
            if isinstance(node.op,ast.Mult):return self.group(a,6)+r'\cdot '+self.group(b,6)
            if isinstance(node.op,ast.Sub):return self.group(a,5)+'-'+self.group(b,6)
            return self.group(a,5)+'+'+self.group(b,5)
        if isinstance(node,ast.Call):
            name=node.func.id;args=[self.visit(a) for a in node.args]
            if name in ('min','max'):
                if len(args)<2:raise ValueError('min/max require at least two scalar arguments')
                return '\\'+name+r'\left('+r',\,'.join(args)+r'\right)'
            if name=='clamp':
                if len(args)!=3:raise ValueError('clamp requires three arguments')
                v,lo,hi=args
                return r'\max\left('+lo+r',\,\min\left('+hi+r',\,'+v+r'\right)\right)'
            if len(args)!=1:raise ValueError(name+' requires one argument')
            a=args[0]
            if name=='floor':return r'\left\lfloor '+a+r'\right\rfloor'
            if name=='sqrt':return r'\sqrt{'+a+'}'
            if name=='exp':return r'e^{'+a+'}'
            if name=='abs':return r'\left|'+a+r'\right|'
            return '\\'+('ln' if name=='log' else name)+r'\left('+a+r'\right)'
        if isinstance(node,ast.IfExp):
            lines=[];current=node
            while isinstance(current,ast.IfExp):
                lines.append(self.visit(current.body)+r' & '+self.condition(current.test))
                current=current.orelse
            lines.append(self.visit(current)+r' & \text{otherwise}')
            return r'\begin{cases}'+r'\\'.join(lines)+r'\end{cases}'
        if isinstance(node,(ast.Compare,ast.BoolOp)):
            # The evaluator casts booleans to 0/1 in a numerical expression.
            return r'\mathbf{1}_{\{'+self.condition(node)+r'\}}'
        raise ValueError('Unsupported mathematical syntax')

    def condition(self,node):
        if isinstance(node,ast.BoolOp):
            op=r'\land ' if isinstance(node.op,ast.And) else r'\lor '
            return op.join(r'\left('+self.condition(n)+r'\right)' for n in node.values)
        if isinstance(node,ast.Compare):
            ops={ast.Lt:'<',ast.LtE:r'\le ',ast.Gt:'>',ast.GtE:r'\ge ',ast.Eq:'=',ast.NotEq:r'\ne '}
            return self.visit(node.left)+''.join(ops[type(op)]+self.visit(right) for op,right in zip(node.ops,node.comparators))
        return self.visit(node)+r'\ne 0'

    def group(self,node,required):
        precedence=10
        if isinstance(node,ast.IfExp):precedence=1
        elif isinstance(node,ast.UnaryOp):precedence=7
        elif isinstance(node,ast.BinOp):precedence=8 if isinstance(node.op,ast.Pow) else 6 if isinstance(node.op,(ast.Mult,ast.Div)) else 5
        value=self.visit(node)
        return r'\left('+value+r'\right)' if precedence<required else value

# These are the existing explanatory overview equations, not execution formulas.
OVERVIEW={
 'M_N=Q·C_TN/1000':r'M_N=\frac{Q C_{\mathrm{TN}}}{1000}',
 'ΔM_h=M_org·(1−exp(−k_h·fT))':r'\Delta M_h=M_{\mathrm{org}}\left(1-e^{-k_h f_T}\right)',
 'f_Q=1−exp(−Q_blackwater/V)':r'f_Q=1-e^{-Q_{\mathrm{blackwater}}/V}',
 'M_new=M_reacted−M_out':r'M^{t+1}=M_{\mathrm{reacted}}-M_{\mathrm{out}}',
 'W_new=W_old+Q/A+P−E−T−D':r'W^{t+1}=W^t+\frac{Q}{A}+P-E-T-D',
 'Se=(θ−θr)/(θs−θr)':r'S_e=\frac{\theta-\theta_r}{\theta_s-\theta_r}',
 'K=Ks·Se^0.5·[1−(1−Se^(1/m))^m]^2':r'K=K_s S_e^{1/2}\left[1-\left(1-S_e^{1/m}\right)^m\right]^2',
 'f_flush=1−exp(−D/W_new)':r'f_{\mathrm{flush}}=1-e^{-D/W^{t+1}}',
 'ΔN_min=N_org·(1−exp(−k_min·fT·fW))':r'\Delta N_{\mathrm{min}}=N_{\mathrm{org}}\left(1-e^{-k_{\mathrm{min}} f_T f_W}\right)',
 'ΔN_nit=N_NH4·(1−exp(−k_nit·fT·fO2))':r'\Delta N_{\mathrm{nit}}=N_{\mathrm{NH}_4}\left(1-e^{-k_{\mathrm{nit}} f_T f_{O_2}}\right)',
 'ΔN_den=min(N_NO3·(1−exp(−k_den·fT·fAn·fC)),COD/r_CN)':r'\Delta N_{\mathrm{den}}=\min\left(N_{\mathrm{NO}_3}\left(1-e^{-k_{\mathrm{den}} f_T f_{\mathrm{An}} f_C}\right),\frac{\mathrm{COD}}{r_{\mathrm{CN}}}\right)',
 'N_gas=N_N2O,nit+N_den+N_NH3':r'N_{\mathrm{gas}}=N_{\mathrm{N_2O,nit}}+N_{\mathrm{den}}+N_{\mathrm{NH}_3}',
 'GDD_new=GDD_old+max(T−Tbase,0)':r'\mathrm{GDD}^{t+1}=\mathrm{GDD}^t+\max(T-T_{\mathrm{base}},0)',
 'ΔB_pot=R_solar·RUE·canopy·area·fWater':r'\Delta B_{\mathrm{pot}}=R_{\mathrm{solar}}\,\mathrm{RUE}\,c_{\mathrm{canopy}}\,A\,f_{\mathrm{water}}',
 'N_demand=ΔB_pot·fN':r'N_{\mathrm{demand}}=\Delta B_{\mathrm{pot}} f_N',
 'N_uptake=min(N_demand,N_supply,N_mineral)':r'N_{\mathrm{uptake}}=\min(N_{\mathrm{demand}},N_{\mathrm{supply}},N_{\mathrm{mineral}})',
 'N0+ΣN_in=N_stock+ΣN_crop+ΣN_gas+ΣN_leach':r'N_0+\sum N_{\mathrm{in}}=N_{\mathrm{stock}}+\sum N_{\mathrm{crop}}+\sum N_{\mathrm{gas}}+\sum N_{\mathrm{leach}}',
 'ε_day=N_old+N_in−N_new−N_crop−N_gas−N_leach':r'\varepsilon_d=N^t+N_{\mathrm{in}}-N^{t+1}-N_{\mathrm{crop}}-N_{\mathrm{gas}}-N_{\mathrm{leach}}',
}

@lru_cache(maxsize=2048)
def format_formula(source,lhs='',mode='expression'):
    if not isinstance(source,str) or not 1<=len(source)<=1600:raise ValueError('Formula length must be 1–1600 characters')
    if mode=='summary':
        key=''.join(source.split()).replace('Q黑水','Q_blackwater').replace('冠层','canopy').replace('面积','area')
        tex=source[6:].strip() if source.startswith('latex:') else OVERVIEW.get(key)
        if not tex:raise ValueError('Unknown overview notation; use latex: followed by a TeX equation')
        return dict(source=source,latex=tex,variables=[],mode='summary')
    if mode!='expression':raise ValueError('Unknown formula notation mode')
    expression=Expression(source)
    names=sorted(expression.dependencies|({lhs} if lhs else set()))
    symbols={k:symbol(k) for k in names}
    for name,value in list(symbols.items()):
        if sum(symbol(n)==value for n in names)>1:symbols[name]='{'+value+'}^{'+roman(name)+'}'
    tex=Printer(symbols).visit(expression.tree)
    if lhs:tex=symbols[lhs]+'='+tex
    return dict(source=source,latex=tex,variables=[dict(key=k,latex=symbols[k]) for k in names],mode='expression')

def register(app):
    from .engine import ModelError
    @app.post('/api/notation')
    def notation(body:dict):
        items=body.get('items')
        if not isinstance(items,list) or not 1<=len(items)<=200:raise ModelError('Supply 1–200 formulas')
        result=[]
        for item in items:
            try:
                if not isinstance(item,dict):raise ValueError('Formula item must be an object')
                result.append(format_formula(item.get('source'),item.get('lhs',''),item.get('mode','expression')))
            except (ValueError,TypeError,KeyError,RecursionError) as exc:result.append(dict(error=str(exc)))
        return dict(items=result)
