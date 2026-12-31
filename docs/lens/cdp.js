// node cdp.js "expression": runs it in the test page on the headset, as if tapped
(async()=>{const l=await(await fetch('http://127.0.0.1:9333/json')).json();const t=l.find(x=>x.url.startsWith('http://localhost:8123'));if(!t){console.log('no page',l.length,'pages open');process.exit(2)}
const w=new WebSocket(t.webSocketDebuggerUrl);w.onopen=()=>w.send(JSON.stringify({id:1,method:'Runtime.evaluate',params:{expression:process.argv[2],userGesture:true,awaitPromise:true,returnByValue:true}}));
w.onmessage=m=>{const r=JSON.parse(m.data);if(r.id==1){console.log(JSON.stringify(r.result.result.value??r.result));process.exit()}};setTimeout(()=>{console.log('no answer');process.exit(3)},9000)})()
