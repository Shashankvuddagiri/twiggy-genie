import {useEffect, useRef, useState, type FormEvent} from "react"
import {ArrowLeft, ArrowRight, Check, ChefHat, ChevronDown, Drumstick, Egg, Eye, EyeOff, House, IndianRupee, Leaf, LockKeyhole, LogOut, Mail, MapPin, Plus, Sprout, X} from "lucide-react"
import {api, login, reset, type Profile} from "./api"
import "./profile.css"

const diets = [
  ["veg","Vegetarian",Leaf], ["jain","Jain",Sprout],
  ["eggetarian","Eggetarian",Egg], ["nonveg","Non-veg",Drumstick]
] as const
const allergens: Record<string,string> = {
  peanut:"Peanuts", tree_nut:"Tree nuts", dairy:"Dairy", gluten:"Gluten",
  egg:"Eggs", soy:"Soy", shellfish:"Shellfish"
}
const cities = ["Bengaluru","Chennai","Delhi","Hyderabad","Mumbai","Pune"]
type Mode = "Preferences" | "Sign in" | "Register"
type Props = {profile:Profile; close:()=>void; initial:Mode}

export function Settings({profile,close,initial}:Props){
  const dialog = useRef<HTMLDialogElement>(null)
  const content = useRef<HTMLDivElement>(null)
  const [mode,setMode] = useState<Mode>(initial)
  const [step,next] = useState(false)
  const [error,report] = useState("")
  const [busy,wait] = useState(false)
  const [visible,reveal] = useState(false)
  const [draft,edit] = useState(profile)
  const guest = sessionStorage.guest==="true"
  const signup = mode==="Register"
  const signIn = mode==="Sign in"
  const details = !signIn && (!signup || step)
  const title = signIn?"Welcome back":signup&&!step?"Create your account":signup?"Your food profile":"Your preferences"
  const helper = signIn?"Sign in to use your saved preferences.":signup&&!step?"Start with your email and a password.":"Choose how Genie finds meals for you."
  const change=(v:Partial<Profile>)=>edit(old=>({...old,...v}))

  useEffect(()=>{
    const el=dialog.current!
    el.showModal()
    return ()=>el.close()
  },[])
  useEffect(()=>{
    content.current?.scrollTo(0,0)
    reveal(false)
    report("")
  },[mode,step])
  function switchTo(value:Mode){
    if(busy)return
    setMode(value)
    next(false)
  }
  async function submit(e:FormEvent<HTMLFormElement>){
    e.preventDefault()
    if(busy)return
    if(signup&&!step){next(true);return}
    const fields=new FormData(e.currentTarget)
    const credentials={email:fields.get("email"),password:fields.get("password")}
    const preferences={city:draft.city,address:draft.address?.trim()||null,diet:draft.diet,
      budget:draft.budget,allergens:draft.allergens}
    report("")
    wait(true)
    try{
      if(signIn)await login("auth/login",credentials)
      else if(signup)await login("auth/signup",{...credentials,...preferences})
      else await api("profile",preferences,"PUT")
      location.reload()
    }catch(err){
      const message=(err as Error).message
      if(signup&&message.includes("registered")){
        next(false)
        requestAnimationFrame(()=>report(message))
      }else report(message)
      wait(false)
    }
  }
  const options={...allergens}
  for(const item of profile.allergens)if(!options[item])options[item]=item
  return <dialog ref={dialog} className="profileBox" aria-labelledby="accountTitle"
     onCancel={e=>{e.preventDefault();if(!busy)close()}}>
    <section className="profileLayout">
      <div className="profileArt">
        <div className="wordmark"><ChefHat/> Twiggy <em>Genie</em></div>
        <div className="pitch">{signIn?<>Good to see <em>you again.</em></>:<>Good food,<br/><em>your way.</em></>}</div>
        <img src="/genie.webp" alt=""/>
        <div className="profileFoot">
          {guest?<><span>Demo session</span><p>Signing in or registering opens a separate cart.</p></>:<span><Check/> Signed in</span>}
          {details&&!signup&&<button disabled={busy} onClick={reset}><LogOut/>{guest?"Start fresh demo":"Sign out"}</button>}
        </div>
      </div>
      <div className="profileMain">
        <div className="profileTop">
          {guest?<div className="switcher">{(["Preferences","Sign in","Register"] as const).map(t=>
            <button key={t} aria-pressed={mode===t} onClick={()=>switchTo(t)}>{t}</button>)}</div>:<strong>My account</strong>}
          <button aria-label="Close" disabled={busy} onClick={close}><X/></button>
        </div>
        <form key={mode} onSubmit={submit}>
          <div ref={content} className="profileContent">
            {signup&&<div className="stepLabel">Step {step?2:1} of 2 <i/><i className={step?"filled":""}/></div>}
            <h2 id="accountTitle">{title}</h2>
            <p>{helper}</p>
            {(signIn||signup)&&<div hidden={details}>
              <label htmlFor="accountMail">Email</label>
              <div className="entry"><Mail/><input required name="email" id="accountMail" type="email" autoComplete="email" placeholder="you@example.com"/></div>
              <label htmlFor="accountSecret">Password</label>
              <div className="entry"><LockKeyhole/><input required id="accountSecret" name="password" type={visible?"text":"password"}
                 autoComplete={signup?"new-password":"current-password"} minLength={8} maxLength={256}
                 placeholder={signup?"At least 8 characters":"Enter your password"}/>
                 <button type="button" aria-label={visible?"Hide password":"Show password"} onClick={()=>reveal(!visible)}>{visible?<EyeOff/>:<Eye/>}</button></div>
            </div>}
            {details&&<>
              <div className="fields">
                <div><label htmlFor="city">City</label>
                <div className="entry"><MapPin/><select id="city" value={draft.city} onChange={e=>change({city:e.target.value})}>
                  {Array.from(new Set([...cities,profile.city])).map(city=><option key={city}>{city}</option>)}
                </select><ChevronDown/></div></div>
                <div><label htmlFor="limit">Order budget</label>
                <div className="entry"><IndianRupee/><input id="limit" type="number" inputMode="numeric" min={1} max={2147483647} required value={draft.budget||""} onChange={e=>change({budget:Number(e.target.value)})}/></div></div>
              </div>
              <label htmlFor="address">Address {!signup&&<small>Optional</small>}</label>
              <div className="entry"><House/><input id="address" autoComplete="street-address" placeholder="House number, street, neighbourhood" maxLength={500} required={signup} pattern=".*\S.*" value={draft.address||""} onChange={e=>change({address:e.target.value})}/></div>
              <fieldset><legend>Diet</legend><div className="dietTiles">{diets.map(([value,label,Icon])=>
                <button key={value} type="button" aria-pressed={value===draft.diet} onClick={()=>change({diet:value})}><Icon/>{label}</button>)}</div></fieldset>
              <fieldset><legend>Allergens to avoid</legend><div className="allergyList">{Object.entries(options).map(([value,label])=>{
                const checked=draft.allergens.includes(value)
                return <button type="button" key={value} aria-pressed={checked} onClick={()=>change({allergens:checked?draft.allergens.filter(a=>a!==value):[...draft.allergens,value]})}>
                  {checked?<Check/>:<Plus/>}{label}</button>
              })}</div></fieldset>
              <small>Genie filters by listed allergens. Check with the restaurant if you have an allergy.</small>
            </>}
            <div className="mobileNote">
              {guest&&<small>Signing in or registering opens a separate cart.</small>}
              {details&&!signup&&<button type="button" disabled={busy} onClick={reset}><LogOut/>{guest?"Start fresh demo":"Sign out"}</button>}
            </div>
          </div>
          <div className="profileActions">
            {error&&<p role="alert">{error}</p>}
            <div className="row">
              {signup&&step&&<button type="button" onClick={()=>next(false)} disabled={busy}><ArrowLeft/>Back</button>}
              <button className="primary" disabled={busy} type="submit">
                {busy?"Just a moment…":signIn?"Sign in":signup?(step?"Register":"Continue"):"Save preferences"}<ArrowRight/>
              </button>
            </div>
          </div>
        </form>
      </div>
    </section>
  </dialog>
}
