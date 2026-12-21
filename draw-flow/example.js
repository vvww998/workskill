[{
 project:"请求回执 · 教学示例",title:"发送与重试",desc:"虚构示例，最多发两次。",
 nodes:{
 A:["发出请求","示例 · send","记录发送次数"],
 B:["检查应答","示例 · receive","按结果分支"],
 C:["等待重试","示例 · retry","还剩一次机会"],
 D:["确认完成","示例 · success","结束等待"],
 E:["终止发送","示例 · fail","记录失败"]
 },
 edges:[["A","B"],["B","C","重试"],["C","A","再次发送"],["B","D","成功"],["B","E","失败"]],
 reset:()=>({attempts:0,status:"空闲"}),
 step(s,f,emit){
 if(f.op==="send"){s.attempts++;s.status="等待";emit("A","已发送","TX "+s.attempts);return}
 emit("B","收到结果 "+f.code,"RX "+f.code);
 if(f.code===0){s.status="完成";emit("D","应答成功")}
 else if(f.code===2&&s.attempts<2){s.status="重试";emit("C","可再试一次")}
 else{s.status="失败";emit("E","不可再试")}
 },
 cases:[
 {title:"首次成功",steps:[{op:"send",note:"首次发送",expect:"A"},{op:"ack",code:0,at:10,note:"正常确认",expect:"B D"}],check:s=>s.status==="完成"&&s.attempts===1},
 {title:"重试耗尽",steps:[{op:"send",note:"首次发送",expect:"A"},{op:"ack",at:20,code:2,note:"暂时失败",expect:"B C"},{op:"send",at:120,note:"等待结束",expect:"A"},{op:"ack",at:140,code:2,note:"已达上限",expect:"B E"}],check:s=>s.status==="失败"&&s.attempts===2}
 ]
}]
