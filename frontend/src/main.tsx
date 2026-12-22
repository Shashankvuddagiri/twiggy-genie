import {useEffect,useRef,useState} from "react"
import {createRoot} from "react-dom/client"
import {ArrowUp, ArrowRight, MapPin, ChevronDown, ShoppingBag, Star, Clock3, Plus, Minus, Sparkles, Leaf, Soup, Flame, Cookie, UserRound, Check, LoaderCircle, Package, X, MessagesSquare, Bike, Trash2, ChevronLeft, ChevronRight} from "lucide-react"
import "@fontsource-variable/dm-sans"
import "@fontsource/fraunces/latin-600.css"
import "./style.css"
import {api,chat,login,stream,defaults,Cart,Match,Profile,Reply} from "./api"
import {Genie,Food} from "./art"
import {Settings} from "./profile"

type Send=(text:string,label?:string,reply?:string)=>void
type Order={id:string;status:string;total:number}
const stages=["PLACED","ACCEPTED","PREPARING","OUT_FOR_DELIVERY","DELIVERED"]
const pretty=(s:string)=>s.toLowerCase().replaceAll("_"," ")
const final=(s:string)=>["CANCELLED","DELIVERED"].includes(s)
const tools:Record<string,string>={get_menu:"Reading menu",search_restaurants:"Finding restaurants",add_to_cart:"Updating cart",view_cart:"Checking cart",preview_order:"Reviewing order",place_order:"Confirming order",track_order:"Checking delivery",cancel_order:"Cancelling order"}
function Picks({rows,send,count=1}:{rows:Match[];send:Send;count?:number}){
 const [page,set]=useState(0)
 return <section className="picks">
 <div className="row"><h3>Restaurant picks</h3><div className="arrows"><button aria-label="Previous picks" disabled={!page} onClick={()=>set(page-3)}><ChevronLeft/></button><button aria-label="Next picks" disabled={page+3>=rows.length} onClick={()=>set(page+3)}><ChevronRight/></button></div></div>
 <div className="grid">{rows.slice(page,page+3).map(r=><article key={r.restaurant_id}>
 <button className="card" onClick={()=>send("Show menu for "+r.restaurant_id,"Menu · "+r.name)}>
 <Food name={r.dish_name}/><span className="rating"><Star size={12} fill="currentColor"/>{r.rating}</span>
 <strong>{r.name}</strong><small>{r.cuisine} · <Clock3 size={12}/> {r.eta_minutes} min</small>
 </button>
 <div className="dish"><div><small>{count>1?count+" × ":""}{r.dish_name}</small><b>₹{r.price*count}</b></div>
 <button className="add" aria-label={"Add "+r.dish_name} onClick={()=>send("Add "+count+" "+r.dish_id,"Add "+r.dish_name)}><Plus/></button></div>
 </article>)}</div></section>
}

function Message({reply,send,latest}:{reply:Reply;send:Send;latest:boolean}){
 const d=reply.data
 const confirm=d.status==="SECOND_APPROVAL_REQUIRED"
 const approval=d.cart||confirm
 const placed=d.status==="PLACED"&&reply.tools.includes("place_order")
 return <div className="response">
 <div className="agent"><Sparkles size={16}/> Genie {reply.tools.map(t=><small className={reply.ok?"":"failed"} key={t}>{reply.ok?<Check/>:<X/>}{t}</small>)}</div>
 <div className={reply.ok?"bubble":"bubble error"}>{placed?"Order placed! Follow the live updates below.":reply.message}</div>
 {d.restaurants?.length?<Picks rows={d.restaurants} count={d.quantity} send={send}/>:null}
 {d.dishes&&<div className="menu">{d.dishes.map(i=><div className="row" key={i.id}>
 <div>{i.name} · ₹{i.price}<small>{i.veg_type} · {i.allergens?i.allergens.join(", ")||"No listed allergens":"Allergens unknown"}</small></div>
 <button className="add" disabled={!d.is_open} aria-label={"Add "+i.name} onClick={()=>send("Add "+i.id,"Add "+i.name)}><Plus/></button></div>)}</div>}
 {approval&&latest&&<div className="approval"><small>Expires at {new Date(d.expires_at!).toLocaleTimeString()}</small>
 <button className="primary" onClick={()=>send("yes","Confirm order",reply.id)}>{confirm?"Confirm again":"Place order"} · ₹{d.cart?.total??d.total}</button>
 <button onClick={()=>send("no","Not now",reply.id)}>Not now</button></div>}
 </div>
}

function Tracker({order,update,send}:{order:Order;update:(status:string)=>void;send:Send}){
 const [failed,fail]=useState(false),[attempt,retry]=useState(0)
 const [asking,ask]=useState(false)
 const done=final(order.status)
 useEffect(()=>{
   if(done)return
   const ctrl=new AbortController()
   async function read(){
     try{
       for await(const event of stream("orders/"+order.id+"/events",undefined,ctrl.signal)){
         update(event.status)
         if(final(event.status))return
       }
       fail(true)
     }catch{if(!ctrl.signal.aborted)fail(true)}
   }
   read()
   return ()=>ctrl.abort()
 },[order.id,done,attempt])
 return <section className="tracking">
 <div className="row"><b><Bike/> {pretty(order.status)}</b> ₹{order.total}</div>
 <small>Order #{order.id.slice(0,8)}</small>
 {order.status!=="CANCELLED"&&<div className="steps">{stages.map((s,i)=><i title={pretty(s)} key={s} className={i<=stages.indexOf(order.status)?"complete":""}/>)}</div>}
 {failed&&!done&&<button onClick={()=>{fail(false);retry(attempt+1)}}>Reconnect live updates</button>}
 {!done&&(asking?<div className="row"><button onClick={()=>ask(false)}>Keep order</button><button onClick={()=>{ask(false);send("cancel order "+order.id,"Cancel order")}}>Confirm cancellation</button></div>:<button onClick={()=>ask(true)}>Cancel order</button>)}
 </section>
}

function App(){
 const [profile,setProfile]=useState(defaults),[settings,show]=useState(false)
 const [cart,setCart]=useState<Cart>({items:[],budget:0,total:0,issues:[]})
 const [messages,log]=useState<{text:string;reply?:Reply}[]>([])
 const [rows,picks]=useState<Match[]>([]),[busy,setBusy]=useState(true),[tool,progress]=useState("")
 const [input,write]=useState(""),[error,report]=useState(""),[ready,init]=useState(false)
 const [orders,setOrders]=useState<Order[]>(()=>JSON.parse(sessionStorage.orders||"[]"))
 const [panel,open]=useState<"orders"|"cart"|null>(null)
 const view=useRef<HTMLDivElement>(null)
 useEffect(()=>{sessionStorage.orders=JSON.stringify(orders)},[orders])
 useEffect(()=>{
  async function start(){
   try{
     if(!sessionStorage.token){
       const {city,diet,budget,allergens}=defaults
       await login("eval/token",{city,diet,budget,allergens})
     }
     setProfile(await api<Profile>("profile"))
     const current=await chat("show my cart",undefined,progress)
     if(!current.ok)throw Error(current.message)
     setCart(current.data as Cart)
     const result=await chat("browse nearby",undefined,progress)
     if(!result.ok)throw Error(result.message)
     picks(result.data.restaurants||[])
     init(true)
   }catch(err){report((err as Error).message)}
   finally{setBusy(false);progress("")}
  }
  start()
 },[])
 useEffect(()=>{if(messages.length&&view.current)view.current.scrollTop=view.current.scrollHeight},[messages,busy,error])
 const last=messages.at(-1)?.reply
 const send:Send=async(text,label,reply)=>{
   if(busy||!ready||!text.trim())return
   open(null);write("");report("");setBusy(true)
   log(m=>[...m,{text:label||text}])
   try{
     const result=await chat(text,reply||last?.id,progress)
     log(m=>[...m.slice(0,-1),{text:label||text,reply:result}])
     const d=result.data
     if(d.items)setCart(d as Cart)
     if(d.cart)setCart(d.cart)
     if(d.order_id&&d.status){
       const order={id:d.order_id,status:d.status,total:d.total!}
       setOrders(list=>[order,...list.filter(i=>i.id!==order.id)])
       if(result.tools.includes("place_order"))setCart({items:[],total:0,budget:profile.budget,issues:[]})
     }
   }catch(err){report((err as Error).message)}
   finally{progress("");setBusy(false)}
 }
 const total=cart.items.reduce((n,i)=>n+i.quantity,0)
 const tracking=orders.map(order=><Tracker key={order.id} order={order} send={send} update={status=>setOrders(list=>list.map(o=>o.id===order.id&&!final(o.status)&&
   (status==="CANCELLED"||stages.indexOf(status)>stages.indexOf(o.status))?{...o,status}:o))}/>)
 return <>
 <header><div className="wrap">
 <div className="brand"><span><Leaf fill="#ddfb96" strokeWidth={1.6}/></span>Twiggy <em>Genie</em></div>
 <nav><button className={!panel?"active":""} onClick={()=>open(null)}><MessagesSquare/> Chat</button>
 <button className={panel==="orders"?"active":""} onClick={()=>open("orders")}><Package/> Orders{orders.some(o=>!final(o.status))&&<i/>}</button></nav>
 <div className="account"><button onClick={()=>show(true)}><MapPin/>{profile.city}<ChevronDown size={14}/></button>
 <button className="avatar" aria-label="Profile" onClick={()=>show(true)}><UserRound/></button>
 <button className="mobileCart" aria-label="Open cart" onClick={()=>open("cart")}><ShoppingBag/> {total}</button></div>
 </div></header>
 <main className="wrap">
 <section className="conversation">
 <div className="scroll" ref={view}>
 {!messages.length&&<>
 <section className="hero"><div><b><Sparkles size={17}/> YOUR FOOD GENIE</b>
 <h1>What are you<br/>craving today?</h1><p>Tell me what sounds good. I’ll find it nearby.</p></div><Genie/></section>
 <div className="chips">{[[Soup,"Find a dosa"],[Flame,"Something spicy"],[Cookie,"Dessert under 200"]].map(([Icon,title])=><button key={String(title)} disabled={busy} onClick={()=>send(String(title))}><Icon size={17}/>{String(title)}</button>)}</div>
 {rows.length?<Picks rows={rows} send={send}/>:ready?<p>No matches nearby. Try changing your preferences.</p>:null}
 </>}
 {messages.map((m,i)=><div key={i}><div className="user">{m.text}</div>{m.reply&&<Message reply={m.reply} send={send} latest={i===messages.length-1}/>}</div>)}
 {error&&<p role="alert">{error} <button onClick={()=>location.reload()}>Reconnect</button></p>}
 </div>
 <div className="compose">
 <div role="status" aria-live="polite">{busy&&<><LoaderCircle className="spin"/>{tool?tools[tool]+" · "+tool:"Connecting to Genie…"}</>}</div>
 <form onSubmit={e=>{e.preventDefault();send(input)}}><Sparkles/><input aria-label="Message Genie" value={input} maxLength={1000} onChange={e=>write(e.target.value)} placeholder="Ask Genie for a dish or cuisine…" />
 <button aria-label="Send message" disabled={busy||!ready||!input.trim()}><ArrowUp/></button></form>
 </div>
 </section>
 {panel&&<button aria-label="Close panel" className="shade" onClick={()=>open(null)}/>}
 <aside className={panel?"open":""}>
 <div className="row"><h2>{panel==="orders"?<><Package/> Your orders</>:<><ShoppingBag/> Your cart <span>{total}</span></>}</h2>
 {panel&&<button aria-label="Close sidebar" onClick={()=>open(null)}><X/></button>}</div>
 <fieldset disabled={busy||!ready}>
 {panel!=="orders"&&<>
 {!total?<div className="empty"><div><ShoppingBag strokeWidth={1.4}/><Sparkles/></div><h3>Your cart is empty</h3><p>Add a dish from a restaurant<br/>or ask Genie for ideas.</p></div>:
 <>{cart.items.map(i=><section key={i.dish_id} className="line"><div className="row"><strong>{i.name}</strong>₹{i.subtotal}</div>
 <div className="row"><div className="stepper">
 <button aria-label={"Decrease "+i.name} disabled={i.quantity===1} onClick={()=>send("Set "+i.dish_id+" to "+(i.quantity-1),"One less "+i.name)}><Minus/></button>{i.quantity}
 <button aria-label={"Increase "+i.name} onClick={()=>send("Set "+i.dish_id+" to "+(i.quantity+1),"One more "+i.name)}><Plus/></button></div>
 <button aria-label={"Remove "+i.name} onClick={()=>send("Remove "+i.dish_id,"Remove "+i.name)}><Trash2 size={16}/></button></div></section>)}
 {cart.issues.map(t=><p role="alert" key={t}>{t}</p>)}
 <div className="row subtotal">Total <b>₹{cart.total}</b></div>
 <button className="primary" disabled={!!cart.issues.length} onClick={()=>send("checkout","Review order")}>Review order <ArrowRight/></button></>}
 <div className="budget"><div className="row">Order budget<b>₹{cart.budget||profile.budget}</b></div>
 <progress max={cart.budget||profile.budget} value={cart.total}/>
 <small>₹{Math.max(0,(cart.budget||profile.budget)-cart.total)} remaining</small></div>
 <button className="prefs" onClick={()=>show(true)}><Leaf/>{profile.diet} · {profile.allergens.join(", ")||"No allergies set"}<ChevronRight/></button>
 </>}
 {orders.length>0&&panel!=="orders"&&<h3>Latest order</h3>}
 {panel==="orders"&&!orders.length&&<p>Orders placed in this tab will appear here.</p>}
 {tracking.map((component,i)=><div key={orders[i].id} hidden={panel!=="orders"&&i>0}>{component}</div>)}
 </fieldset>
 </aside>
 </main>
 {orders.length>0&&<button className="floating" onClick={()=>open("orders")}><Bike/> {pretty(orders[0].status)}</button>}
 {settings&&<Settings profile={profile} close={()=>show(false)}/>}
 </>
}
createRoot(document.getElementById("root")!).render(<App/>)


