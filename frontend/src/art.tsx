// Original inline artwork. Food is illustrative and selected by cuisine.
export function Genie(){
  return <svg aria-hidden="true" viewBox="0 0 240 174" className="genie">
    <g fill="#ed8b48"><path d="M43 31q0 15 14 17-14 1-14 17-2-15-15-17 14-3 15-17M190 20q0 11 10 12-10 1-10 12-2-11-11-12 10-2 11-12M205 94q0 18 16 19-15 2-16 18-2-16-17-18 15-3 17-19"/></g>
    <g stroke="#184a3c" strokeWidth="3" strokeLinejoin="round" strokeLinecap="round">
    <path fill="#65c79c" d="M63 108Q40 113 41 91C23 87 18 70 27 69q3-9 11 2 0-18 9-11l5 16q6-8 11-2 3 7-5 15l13 2M163 90q19 12 28-12l13 4q-3 39-48 33"/>
    <path fill="#fffaf1" d="M163 72h67l-8 7h-51zM169 71q3-23 27-24 24 0 28 24z"/><circle cx="196" cy="43" r="4" fill="#f4ad45"/>
    <path fill="#65c79c" d="M115 37c-34-3-54 17-55 54-2 41 32 53 65 47 17-3 18 12 1 15q42 9 48-16c5-17-11-19-6-41 5-33-18-58-53-59z"/>
    <path fill="#fffdf4" d="M83 58L72 40Q49 28 65 13q11-10 26-2 23-18 36 4 18-2 22 12 4 14-16 19l-3 6z"/>
    <path fill="none" d="M81 49l49-6m-28-2-4-13m19 11 2-11"/>
    <path fill="#f8aa51" d="M75 116q33 19 75-1l-6 11q-32 17-65 1z"/>
    <path fill="#f8aa51" d="M118 126l22 15-15 2-9-12-10 13-14-1 18-17z"/>
    <path d="M88 79v5m45-5v5" strokeWidth="7"/><path d="M103 92q8 11 16-1" fill="none"/>
    </g><g fill="#ffc29b"><ellipse cx="79" cy="93" rx="8" ry="4"/><ellipse cx="143" cy="93" rx="8" ry="4"/></g>
  </svg>
}

export function Food({name}:{name:string}){
  const rice=/rice|biryani|khichdi/i.test(name)
  const sweet=/custard|dessert|chikki|rasmalai|brownie|jamun/i.test(name)
  const dosa=/dosa|roll|paratha/i.test(name)
  const green=/salad|healthy|sprout|quinoa/i.test(name)
  const colors=sweet?["#f3c4b7","#fad782","#fff1bd"]:green?["#cee1b3","#75ac55","#ffac5b"]:rice?["#f3d388","#ffe5a7","#f8ae37"]:dosa?["#f5c195","#db7430","#f7b44b"]:["#c7ded3","#b84423","#f59d40"]
  return <svg className="food" viewBox="0 0 220 112" preserveAspectRatio="xMidYMid slice" aria-hidden="true">
    <rect width="220" height="112" fill={colors[0]}/>
    <path d="M-4 18L51 -9l40 112-51 19z" fill="#fff" opacity=".26"/>
    <g transform="rotate(-24 35 60)" stroke="white" opacity=".55">{[10,16,48,54].map(x=><path key={x} d={'M'+x+' -20v160'}/>)}</g>
    <circle cx="109" cy="69" r="65" fill="#4f331f" opacity=".14"/>
    <circle cx="110" cy="63" r="63" fill="#fffaf0"/><circle cx="110" cy="63" r="54" fill="#efe5cf"/>
    <circle cx="110" cy="63" r="51" fill={colors[1]}/>
    {Array.from({length:rice?290:43},(_,i)=>{
      const angle=i*2.4, r=Math.sqrt((i+.5)/(rice?290:43))*46
      return <g key={i} transform={'translate('+(110+Math.sin(angle)*r)+' '+(63+Math.cos(angle)*r)+') rotate('+i*79+')'}>
        <rect width={rice?8:14} height={rice?3:13} x="-5" y="-4" rx={rice?2:sweet?7:3} fill={i%4===0?'#fff1cc':i%3===1?'#e77c39':colors[2]} stroke="#a35620" strokeOpacity=".19"/>
      </g>})}
    {dosa&&<g transform="rotate(-29 110 60)"><rect x="43" y="39" width="134" height="43" rx="14" fill="#eea035" stroke="#b65b22" strokeWidth="2"/><path d="M54 48h112l-5 8H48" fill="#ffcb61"/><ellipse cx="167" cy="61" rx="11" ry="21" fill="#a8512a" stroke="#f8c762" strokeWidth="4"/></g>}
    {[1,2,3,4,5,6,7,8].map(i=><g key={i} transform={'translate('+(110+Math.sin(i*8)*i*5)+' '+(62+Math.cos(i*8)*i*5)+') rotate('+i*72+')'}><ellipse rx="8" ry="3" fill="#34754d"/><ellipse cy="4" rx="6" ry="3" fill="#82a541"/></g>)}
    <circle cx="169" cy="86" r="23" fill="#fff6de"/><circle cx="169" cy="86" r="18" fill={sweet?"#ffecac":"#77a65c"}/>
    <path d="M157 87q5-14 18-8t-6 17" fill="none" stroke="#fff" opacity=".75" strokeWidth="3"/>
  </svg>
}
