export function Genie(){
 return <img className="genie" src="/genie.webp" alt="" />
}

// Photos represent dish families. Keep an illustration for dishes without a suitable photo.
const photos = [/upma|khichdi/i,/custard/i,/paratha/i,/dosa/i,/biryani|rice/i,/paneer|manchurian/i,/noodles/i,/salad|quinoa|sprouts/i,/idli|vada$/i,/jamun/i,/chole/i,/brownie/i,/chicken/i,/pav bhaji/i,/dal makhani/i,/puri|chaat/i]
export function Food({name}:{name:string}){
 const tile=photos.findIndex(pattern=>pattern.test(name))
 if(tile>=0)return <span className="food photo" aria-hidden="true"><img loading="lazy" src="/food.webp" alt="" style={{left:(-100*(tile%4)-1)+"%",top:(-100*Math.floor(tile/4)-1)+"%"}}/></span>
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
