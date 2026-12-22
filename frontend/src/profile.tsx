import {useState} from "react"
import {X} from "lucide-react"
import {api,login,reset,Profile,defaults} from "./api"

export function Settings({profile,close}:{profile:Profile;close:()=>void}){
 const [mode,set]=useState("Preferences"), [error,report]=useState(""),[busy,wait]=useState(false)
 const guest=sessionStorage.guest==="true"
 const signup=mode==="Register", auth=mode==="Sign in"
 const original=signup?defaults:profile
 return <div className="overlay"><section className="modal" role="dialog" aria-modal="true" aria-label="Profile">
 <div className="row"><h2>{mode}</h2><button aria-label="Close" onClick={close}><X/></button></div>
 {guest&&<div className="tabs">{["Preferences","Sign in","Register"].map(t=><button key={t} className={mode===t?"active":""} onClick={()=>{set(t);report("")}}>{t}</button>)}</div>}
 <form key={mode} onSubmit={async e=>{
   e.preventDefault(); wait(true)
   const fields=Object.fromEntries(new FormData(e.currentTarget))
   const data={...fields,budget:Number(fields.budget),address:fields.address||null,allergens:String(fields.allergens||"").split(",").map(s=>s.trim()).filter(Boolean)}
   try{
    if(auth||signup)await login(auth?"auth/login":"auth/signup",auth?fields:data)
    else await api("profile",data,"PUT")
    location.reload()
   }catch(err){report((err as Error).message);wait(false)}
 }}>
 {(auth||signup)&&<><label>Email<input required name="email" type="email"/></label><label>Password<input required type="password" name="password" minLength={8} maxLength={256}/></label></>}
 {!auth&&<>
 <label>City<select name="city" defaultValue={original.city}>{["Bengaluru","Chennai","Delhi","Hyderabad","Mumbai","Pune"].map(v=><option key={v}>{v}</option>)}</select></label>
 <label>Address<input name="address" required={signup} defaultValue={original.address||""} placeholder="House, street, locality"/></label>
 <label>Diet<select name="diet" defaultValue={original.diet}>{["veg","jain","eggetarian","nonveg"].map(v=><option key={v}>{v}</option>)}</select></label>
 <label>Allergens (comma separated)<input name="allergens" defaultValue={original.allergens.join(", ")} placeholder="peanut, dairy, gluten"/></label>
 <label>Budget (₹)<input name="budget" type="number" required min={1} defaultValue={original.budget}/></label></>}
 {error&&<p role="alert">{error}</p>}
 <button className="primary" disabled={busy}>{auth||signup?mode:"Save preferences"}</button>
 </form>
 <p>{guest?"You’re in a temporary demo session. Signing in switches carts.":"Signed in"}</p>
 <button onClick={reset}>{guest?"Start fresh demo":"Sign out"}</button>
 </section></div>
}
