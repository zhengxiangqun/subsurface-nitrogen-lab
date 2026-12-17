/** Solver structure equations; actual editable rates are formatted separately from their AST. */
export const spatialEquations:Record<string,string>={
 input:String.raw`\Delta M_{s,i}=M_{s,\mathrm{in}}\frac{L_x}{A}\,w_i\,\Delta t,\quad\sum_iw_i=1`,
 water_boundary:String.raw`Q_p=\frac{I L_x}{1000},\quad Q_P=\frac{P L_x}{1000},\quad S_i=Q_pw_i+Q_Pb_i-ET_i`,
 retention:String.raw`\theta_e(h)=\theta(h)+S_s\max(h,0)`,
 conductivity:String.raw`K_f=\begin{cases}K_L&G_f\ge0\\K_R&G_f<0\end{cases},\quad G_f=g_f-\frac{h_R-h_L}{\Delta\ell}`,
 water_stress:String.raw`ET_i=\min\left(ET_{i,\mathrm{requested}}f_{W,i},\frac{V_{i,\mathrm{extractable}}}{2\Delta t}\right)`,
 velocity:String.raw`\begin{gathered}\frac{\partial\theta_e}{\partial t}=-\nabla\cdot\mathbf q+S,\quad\mathbf q=K(\mathbf e_z-\nabla h)\\u_{\mathrm{fallback}}(h)=\begin{cases}-(-h)^{n-1}&h<0\\h&h\ge0\end{cases}\quad(1<n<2)\end{gathered}`,
 leach:String.raw`F_{\mathrm{adv}}=q_f C_{\mathrm{up}}A_f\Delta t,\quad F_{\mathrm{disp}}=\overline{\theta D}\,A_f\frac{C_L-C_R}{\Delta\ell}\Delta t`,
 hydrolysis:String.raw`\Delta M_h=M_{\mathrm{org}}\left(1-e^{-k_h\Delta t}\right)`,
 nitrification:String.raw`\Delta M_n=M_{\mathrm{NH}_4}\left(1-e^{-k_n\Delta t}\right)`,
 denitrification:String.raw`\Delta M_d=M_{\mathrm{NO}_3}\left(1-e^{-k_d\Delta t}\right)`,
 uptake:String.raw`\Delta M_u=M_{\mathrm{mineral}}\left(1-e^{-k_u\Delta t}\right)\mathbf1_{\{z<Z_r\}}`,
 stock:String.raw`M_{\mathrm{in}}-M_{\mathrm{stock}}-M_{\mathrm{gas}}-M_{\mathrm{uptake}}-M_{\mathrm{leach}}=\varepsilon_N`,
};
export const spatialRateSymbols:Record<string,string>={retention:'theta_vg',conductivity:'conductivity_value',water_stress:'stress_factor',hydrolysis:'k_h',nitrification:'k_n',denitrification:'k_d',uptake:'k_u'};
export const spatialUnits:Record<string,string>={width:'m',depth:'m',alpha:'1/m',ksat:'m/d',initial_head:'m',h:'m',specific_storage:'1/m',max_dt:'d',theta:'m³/m³',theta_r:'m³/m³',theta_s:'m³/m³',water_content:'m³/m³',theta_vg:'m³/m³',water_saturation:'1',stress_factor:'1',field_capacity:'m³/m³',wilting_theta:'m³/m³',diffusivity:'m²/d',dispersivity:'m',root_depth:'m',pipe_depth:'m',source_sigma:'m',retardation:'1',n:'1',vg_n:'1',Se:'1',k_h:'1/d',k_n:'1/d',k_d:'1/d',k_u:'1/d',conductivity_value:'m/d'};
export const spatialNames:Record<string,string>={width:'剖面宽度',depth:'剖面深度',alpha:'持水曲线尺度参数',ksat:'饱和导水率',initial_head:'初始压力水头',h:'压力水头',specific_storage:'比贮水率',max_dt:'最大水流时间步',theta:'吸附参考含水率',theta_r:'残余含水率',theta_s:'饱和含水率',water_content:'局部水量储存',theta_vg:'持水函数输出（不含弹性储水）',water_saturation:'局部有效饱和度',stress_factor:'取水胁迫倍率',field_capacity:'田间持水量',wilting_theta:'萎蔫含水率',diffusivity:'分子扩散系数',dispersivity:'弥散度',root_depth:'根深',pipe_depth:'管深',source_sigma:'管周水源分布尺度',retardation:'参考迟滞因子',n:'van Genuchten形状参数',vg_n:'van Genuchten形状参数',Se:'有效饱和度',k_h:'水解速率',k_n:'硝化速率',k_d:'反硝化速率',k_u:'吸氮速率',conductivity_value:'非饱和导水率'};
export const legacySpatialEquations:Record<string,string>={input:String.raw`M_{s,i}=M_{s,\mathrm{in}}\frac{L_x}{A}w_i`,velocity:String.raw`v=\frac{D_{\mathrm{drain}}}{1000\theta_{\mathrm{ref}}},\quad D_{\mathrm{disp}}=D_0+\alpha_L v`,leach:String.raw`F_{\mathrm{adv}}=\frac{vM\Delta t}{\Delta z},\quad F_{\mathrm{diff}}=\frac{D_{\mathrm{disp}}\Delta t(M_L-M_R)}{\Delta x^2},\quad(v,D)_{\mathrm{NH}_4}=(v,D)/R`};

export const managedSpatialEquations:Record<string,string>={plant:String.raw`N_p^{t+1}=N_p^t+N_{seed}+U_N-N_{litter}-N_{replace}-N_{harvest}-N_{residue}`,stock:String.raw`N_{in}+N_{seed}-N_{soil}-N_{plant}-N_{gas}-N_{harvest}-N_{leach}=\varepsilon_N`};
