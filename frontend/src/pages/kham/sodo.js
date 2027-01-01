/* Hình các vùng trên sơ đồ mặt, cơ thể, răng. Mã vùng: <vùng>[_l|_r trái, phải][_f|_b trước, sau], răng: R11.
   Trái, phải tính theo phía của khách. Đổi mã vùng là mất mốc đã lưu, chỉ sửa nét vẽ. */
const M=(id,ten,d,o={})=>({id,ten,d,...o})
const lat=d=>d.replace(/(-?[\d.]+),(-?[\d.]+)/g,(_,x,y)=>`${+(360-x).toFixed(1)},${y}`)
const doi=(id,ten,d)=>[M(id+'_r',ten+' phải',d),M(id+'_l',ten+' trái',lat(d))]
export const VIEN='M180,34 C252,34 300,84 303,166 C305,226 291,286 263,330 C240,366 211,394 180,394 C149,394 120,366 97,330 C69,286 55,226 57,166 C60,84 108,34 180,34 Z'
export const MAT=[
 M('da_dau','Da đầu','M180,6 C268,6 322,74 321,150 L303,166 C300,84 252,58 180,58 C108,58 60,84 57,166 L39,150 C38,74 92,6 180,6 Z',{ngoai:1}),
 M('co','Cổ','M128,362 L128,430 C150,446 210,446 232,430 L232,362 C214,384 198,394 180,394 C162,394 146,384 128,362 Z',{ngoai:1}),
 M('tran_giua','Trán giữa','M142,20 L218,20 C214,60 212,95 212,124 C190,118 170,118 148,124 C148,95 146,60 142,20 Z'),
 ...doi('tran_ben','Trán bên','M142,20 C146,60 148,95 148,124 C128,124 108,130 92,142 C84,110 78,80 76,40 L76,20 Z'),
 ...doi('thai_duong','Thái dương','M76,20 L76,40 C78,80 84,110 92,142 L80,170 L78,198 L40,200 L40,20 Z'),
 ...doi('go_ma','Gò má','M78,196 C100,206 134,204 158,190 L152,234 C126,246 88,250 52,238 L40,199 Z'),
 ...doi('ma','Má','M52,238 C88,250 120,246 138,239 C133,262 132,284 134,304 C112,314 88,316 66,310 L44,260 Z'),
 ...doi('goc_ham','Góc hàm','M66,310 C88,316 112,314 134,304 L146,322 L150,400 L80,390 Z'),
 M('cam','Cằm','M146,320 C168,332 192,332 214,320 L212,400 L148,400 Z'),
 M('ria','Trên môi','M150,250 L210,250 C216,262 219,276 219,292 L141,292 C141,276 144,262 150,250 Z'),
 ...doi('mui_ma','Rãnh mũi má','M152,236 C143,252 139,272 141,298 L134,304 C131,282 132,258 138,239 Z'),
 M('gian_may','Giữa hai mày','M158,122 L202,122 L198,160 L162,160 Z'),
 M('song_mui','Sống mũi','M164,158 L196,158 L200,216 L160,216 Z'),
 M('dau_mui','Đầu mũi, cánh mũi','M160,214 L200,214 C214,232 212,250 200,254 C188,260 172,260 160,254 C148,250 146,232 160,214 Z'),
 ...doi('mat','Quanh mắt','M84,168 C92,140 148,142 156,168 C148,196 94,198 84,168 Z'),
 M('moi','Môi','M146,294 C160,282 172,284 180,288 C188,284 200,282 214,294 C202,314 158,314 146,294 Z'),
]
export const NETMAT=`<g fill="none" stroke="#6b7a99" stroke-width="1.6" stroke-linecap="round" pointer-events="none"><path d="M92,146 C106,136 134,136 150,144"/><path d="M268,146 C254,136 226,136 210,144"/><path d="M98,168 C108,158 132,158 144,168 C132,177 110,177 98,168 Z"/><path d="M262,168 C252,158 228,158 216,168 C228,177 250,177 262,168 Z"/><circle cx="121" cy="168" r="5"/><circle cx="239" cy="168" r="5"/><path d="M160,240 C166,246 172,244 174,248 M200,240 C194,246 188,244 186,248"/><path d="M148,295 C164,300 196,300 212,295"/><path d="M57,176 C40,166 38,206 52,226 C56,234 62,236 66,232"/><path d="M303,176 C320,166 322,206 308,226 C304,234 298,236 294,232"/></g>`
const lat2=d=>d.replace(/(-?[\d.]+),(-?[\d.]+)/g,(_,x,y)=>`${+(200-x).toFixed(1)},${y}`)
const d2=(id,ten,mat,d)=>{const p=mat==='f'?['r','l']:['l','r'],t={r:'phải',l:'trái'};return[M(`${id}_${p[0]}_${mat}`,`${ten} ${t[p[0]]}`,d),M(`${id}_${p[1]}_${mat}`,`${ten} ${t[p[1]]}`,lat2(d))]}
const TAY='M56,84 C44,86 38,98 37,114 L34,152 C38,158 48,158 52,154 L58,116 Z',CT='M34,155 C38,161 48,161 52,157 L45,212 C41,216 33,216 30,212 Z',BT='M30,215 C34,219 41,219 45,215 L46,232 C44,246 30,248 26,238 Z'
const DUI='M64,222 L98,228 L96,312 C88,318 74,318 68,312 Z',CG='M68,316 C74,322 88,322 95,316 L91,398 C86,402 78,402 74,398 Z',BC='M74,401 C78,405 86,405 91,401 L93,416 C90,424 66,424 66,416 Z'
export const TRUOC=[M('dau_f','Đầu, mặt','M100,10 C116,10 122,24 120,38 C118,52 110,60 100,60 C90,60 82,52 80,38 C78,24 84,10 100,10 Z'),M('co_f','Cổ trước','M90,59 C96,64 104,64 110,59 L112,74 L88,74 Z'),
 ...d2('vai','Vai','f','M87,75 L62,82 L60,94 L99,90 L99,76 Z'),...d2('nguc','Ngực','f','M60,96 L99,92 L99,132 C84,138 68,134 61,122 Z'),M('bung_tren_f','Bụng trên','M63,128 C74,137 90,137 100,134 C110,137 126,137 137,128 L135,164 L65,164 Z'),M('bung_duoi_f','Bụng dưới','M65,166 L135,166 L138,200 L62,200 Z'),
 ...d2('canh_tay','Cánh tay','f',TAY),...d2('cang_tay','Cẳng tay','f',CT),...d2('ban_tay','Bàn tay','f',BT),M('bikini_f','Vùng bikini','M62,203 L138,203 L136,219 L101,227 L99,227 L64,219 Z'),
 ...d2('dui','Đùi trước','f',DUI),...d2('cang_chan','Cẳng chân','f',CG),...d2('ban_chan','Bàn chân','f',BC)]
export const SAU=[M('gay_b','Gáy','M100,10 C116,10 122,24 120,38 C118,52 112,62 112,74 L88,74 C88,62 82,52 80,38 C78,24 84,10 100,10 Z'),
 ...d2('lung_tren','Lưng trên','b','M87,75 L60,83 L62,130 L99,134 L99,76 Z'),M('that_lung_b','Thắt lưng','M63,133 L100,137 L137,133 L135,176 L65,176 Z'),
 ...d2('canh_tay','Cánh tay sau','b',TAY),...d2('cang_tay','Cẳng tay sau','b',CT),...d2('ban_tay','Mu bàn tay','b',BT),...d2('mong','Mông','b','M64,179 L99,179 L99,226 C84,232 66,228 62,216 Z'),
 ...d2('dui','Đùi sau','b','M62,222 C70,234 88,236 98,230 L96,312 C88,318 74,318 68,312 Z'),...d2('bap_chan','Bắp chân','b',CG),...d2('got','Gót chân','b',BC)]
export const RANG=[[18,17,16,15,14,13,12,11,21,22,23,24,25,26,27,28],[48,47,46,45,44,43,42,41,31,32,33,34,35,36,37,38]]
// răng sữa, đánh số quốc tế 51 đến 85
export const RANG_TE=[[55,54,53,52,51,61,62,63,64,65],[85,84,83,82,81,71,72,73,74,75]]
export const VUNG=Object.fromEntries([...MAT.map(z=>['mat:'+z.id,z.ten]),...TRUOC.map(z=>['cothe:'+z.id,z.ten]),...SAU.map(z=>['cothe:'+z.id,z.ten]),...[...RANG,...RANG_TE].flat().map(n=>['rang:R'+n,(n>50?'Răng sữa ':'Răng ')+n])])
export const NHOM={mat:[['Hai má',['ma_r','ma_l']],['Hai gò má',['go_ma_r','go_ma_l']],['Vùng chữ T',['tran_giua','gian_may','song_mui','dau_mui','cam']],['Bên phải',MAT.filter(z=>/_r$/.test(z.id)).map(z=>z.id)],['Bên trái',MAT.filter(z=>/_l$/.test(z.id)).map(z=>z.id)],['Cả mặt',MAT.filter(z=>!z.ngoai).map(z=>z.id)]],cothe:[['Hai đùi trước',['dui_r_f','dui_l_f']],['Bụng',['bung_tren_f','bung_duoi_f']],['Hai mông',['mong_r_b','mong_l_b']],['Lưng',['lung_tren_r_b','lung_tren_l_b','that_lung_b']],['Hai tay',[...TRUOC,...SAU].filter(z=>/tay/.test(z.id)).map(z=>z.id)]],rang:[['Hàm trên',RANG[0].map(n=>'R'+n)],['Hàm dưới',RANG[1].map(n=>'R'+n)],['Tất cả',RANG.flat().map(n=>'R'+n)]]}
export const NHOM_TE=[['Hàm trên',RANG_TE[0].map(n=>'R'+n)],['Hàm dưới',RANG_TE[1].map(n=>'R'+n)],['Tất cả',RANG_TE.flat().map(n=>'R'+n)]]

/** Tên vùng để gợi ý khi gắn ảnh, không trùng. */
export const tenVung=[...new Set([...MAT,...TRUOC,...SAU].map(z=>z.ten))]
