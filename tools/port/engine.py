"""Reproduce the Chobits runtime from the pinned IS WebGAL build."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TOOLS = Path(__file__).resolve().parent
WEBGAL = ROOT / "port/webgal"
BASE_ENTRY = "index-DTMOf1_E.js"
ENTRY = "chobits.entry.js"
CHUNKS = {
    "initRegister-BEARFig6.js": (
        "chobits.register.js", "95cb48200ae8a6a524a59da83813d9289a627c20612004e552881e5344f8e4fe",
    ),
    "index.es-CYXFtCtQ.js": (
        "chobits.pixi.js", "22a31666edf77816569d11c9009e230108f616c9ed1962fd0939499618aecd5d",
    ),
    "live2dAssets-BfyXQfx1.js": (
        "chobits.live2d.js", "dc74c8105738b7d69d8ed2d9719a428a8c17c3f71fe40b13f22bd12f24a9121d",
    ),
    "spineAssets-MeaWar1-.js": (
        "chobits.spine.js", "18161897cbfbcf1c0a99f7dd7fe4b895ac489d6f11b99a614c17ea479bae3612",
    ),
}


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def replace_once(source: str, old: str, new: str) -> str:
    if source.count(old) != 1:
        raise ValueError(f"Expected one WebGAL patch anchor: {old[:90]}")
    return source.replace(old, new, 1)


def build(base: bytes) -> bytes:
    delta = json.loads((TOOLS / "engine-base-delta.json").read_text(encoding="utf-8"))
    if sha256(base) != delta["sha256"]:
        raise ValueError(f"Unexpected IS WebGAL bundle SHA-256: {sha256(base)}")
    source = base.decode("utf-8")
    for offset, old, new in reversed(delta["edits"]):
        if source[offset:offset + len(old)] != old:
            raise ValueError(f"Invalid inherited patch at {offset}")
        source = source[:offset] + new + source[offset + len(old):]
    if sha256(source.encode("utf-8")) != delta["ported_sha256"]:
        raise ValueError("Inherited WebGAL patch did not reproduce the previous Chobits bundle")

    source = replace_once(
        source,
        'i=Gwe(r,n);return i?',
        'i=Gwe(r,n),choiceId=Symbol();return i?',
    )
    source = replace_once(
        source,
        'startFunction:()=>{Qi.render(E.jsx(O5,{store:ke,children:E.jsx(zwe,{chooseOptions:r})})',
        '''startFunction:()=>{
    chobitsInteraction.open(choiceId,
      () => r.filter(option => Zd(option.showCondition))
        .map(option => ({ id: option.jump, text: option.text, enabled: Zd(option.enableCondition) })),
      id => activateChobitsChoice(r.find(option =>
        option.jump === id && Zd(option.showCondition) && Zd(option.enableCondition))));
    Qi.render(E.jsx(O5,{store:ke,children:E.jsx(zwe,{chooseOptions:r})})''',
    )
    source = replace_once(
        source,
        'stopFunction:()=>{Qi.render(E.jsx("div",{}),document.getElementById("chooseContainer"))},'
        'blockingNext:()=>!0,blockingAuto:()=>!0,blockingStateCalculation:()=>!0}};function Gwe',
        'stopFunction:()=>{chobitsInteraction.close(choiceId);'
        'Qi.render(E.jsx("div",{}),document.getElementById("chooseContainer"))},'
        'blockingNext:()=>!0,blockingAuto:()=>!0,blockingStateCalculation:()=>!0}};function Gwe',
    )
    source = replace_once(
        source,
        'const t=aO(),{playSeEnter:r,playSeClick:n}=qC(),i=ZC("choose")',
        'const t=aO(),{playSeEnter:r}=qC(),i=ZC("choose")',
    )
    source = replace_once(
        source,
        '''h=u?()=>{
    if (R.sceneManager.lockSceneWrite) return;
    n();
    R.gameplay.performController.unmountPerform("choose");
    I5(s);
}:()=>{};return E.jsx("div",{className:i("Choose_item_outer",kg.Choose_item_outer),''',
        '''h=u?()=>activateChobitsChoice(s):void 0;return E.jsx("div",{
    "data-webgal-target":s.jump,className:i("Choose_item_outer",kg.Choose_item_outer),''',
    )
    source = replace_once(
        source,
        'if(!B)return f&&t?E.jsx("div",{className:ya.openingLoop_main}):null;',
        'if(!B){if(!f||!t)return null;const ph=E.jsx("div",{className:ya.openingLoop_main}),se0=document.getElementById("html-body__viewport-video");return se0?KT.createPortal(ph,se0):ph;}',
    )
    source = replace_once(
        source,
        'se=l.video==="MV_OP01_phone60.mp4"?document.getElementById("html-body__viewport-video"):null;return se?KT.createPortal(Ce,se):Ce',
        'se=l.video?document.getElementById("html-body__viewport-video"):null;return se?KT.createPortal(Ce,se):Ce',
    )
    source = replace_once(
        source,
        '!w&&E.jsx("div",{className:ya.openingLoop_skipHint,onClick:(D)=>{D.stopPropagation();ge();},children:"点击跳过片头"})',
        'P&&!w&&E.jsx("button",{type:"button",className:"chobits-opening-muted",onClick:unmuteOp,children:"静音播放中 · 点击开启声音"}),'
        'E.jsx("button",{type:"button",className:"chobits-opening-skip",'
        'onClick:D=>{D.stopPropagation();m.current=!0,g.current=!1,ee();},children:"跳过片头"})',
    )
    source = replace_once(
        source,
        'let Y=!1;return D.currentTime=0,D.volume=Math.min(1,Math.max(0,n/100)*Math.max(0,i/100)),D.muted=!1,D.play().then(()=>{Y||(O(!1),T(!1))}).catch(()=>{Y||(J.warn("片头自动播放被浏览器拦截，等待玩家点击"),T(!0))}),()=>{Y=!0,D.pause()}',
        'let Y=!1;const detachBg=attachChobitsVideoBackdrop(D,D.parentElement);return D.currentTime=0,D.volume=Math.min(1,Math.max(0,n/100)*Math.max(0,i/100)),D.muted=!1,D.play().then(()=>{Y||(O(!1),T(!1))}).catch(()=>{if(Y)return;D.muted=!0;D.play().then(()=>{Y||(O(!0),T(!1))}).catch(()=>{Y||(J.warn("片头自动播放被浏览器拦截，等待玩家点击"),T(!0))})}),()=>{Y=!0,detachBg(),D.pause()}',
    )
    source = replace_once(
        source,
        'const Oe=En(l.video,Pr.video),Ce=E.jsxs("div",{className:ya.openingLoop_main,onClick:w?void 0:ge,children:[E.jsx("video",{ref:p,className:ya.openingLoop_video,src:Oe,preload:"auto",playsInline:!0,onClick:ge,onPlaying:ce,onEnded:ee,',
        'const unmuteOp=D=>{D&&D.stopPropagation&&D.stopPropagation();const Y=p.current;X(),Y&&(Y.muted=!1,O(!1))};const Oe=En(l.video,Pr.video),Ce=E.jsxs("div",{className:ya.openingLoop_main,onClick:w?void 0:(P?unmuteOp:ge),children:[E.jsx("video",{ref:p,className:ya.openingLoop_video,src:Oe,preload:"auto",playsInline:!0,onClick:P?unmuteOp:ge,onPlaying:ce,onEnded:ee,',
    )
    source = replace_once(
        source,
        'ee=G.useCallback(()=>{S("hold"),ne()},[ne]),Q=G.useCallback(()=>{const D=p.current;ne(),D&&(D.muted=!1,D.play().then(()=>{T(!1),O(!1)}).catch(Y=>J.warn("片头播放失败",Y)))},[ne])',
        'ee=G.useCallback(()=>{ce(),window.__CHOBITS_OPENING_ACTIVE__=!1,S("hold"),ne()},[ce,ne]),Q=G.useCallback(()=>{const D=p.current;X(),D&&(D.muted=!1,D.play().then(()=>{T(!1),O(!1)}).catch(Y=>J.warn("片头播放失败",Y)))},[X])',
    )
    source = replace_once(
        source,
        'G.useEffect(()=>{if(!(!B||!t)){if(x==="video"){X();return}r||Z()}},[B,t,x,r,X,Z])',
        'G.useEffect(()=>{const active=Boolean(B&&t&&x==="video"&&!r);window.__CHOBITS_OPENING_ACTIVE__=active;if(active){X();const D=M();if(D){const stop=()=>{window.__CHOBITS_OPENING_ACTIVE__&&D.pause()};D.addEventListener("play",stop);return()=>D.removeEventListener("play",stop)}return}if(B&&t&&!r)Z()},[B,t,x,r,X,Z])',
    )
    source = replace_once(
        source,
        'const D=()=>{if(!t||m.current)return;const Y=p.current;if(Y&&x==="video"){Y.currentTime=0,Y.muted=!1,Y.play().catch(ve=>J.warn("片头重放失败",ve));return}S("video")};',
        'const D=()=>{if(!t)return;m.current=!1;const Y=p.current;if(Y&&x==="video"){Y.currentTime=0,Y.muted=!1,Y.play().catch(ve=>J.warn("片头重放失败",ve));return}S("video")};',
    )
    source = replace_once(
        source,
        'p=rt(_=>_.GUI.isEnterGame),',
        'p=rt(_=>_.GUI.isEnterGame),mangaOpen=rt(_=>_.GUI.showMangaReader),',
    )
    source = replace_once(
        source,
        'const _=document.getElementById("currentBgm");_&&(l===0?_.volume=s:b(_,s,l),_.src&&p&&_.play().catch(()=>{}))},[r,t,e.bgm.src,s,l,p])',
        'const _=document.getElementById("currentBgm");if(_&&(mangaOpen||window.__CHOBITS_OPENING_ACTIVE__)){_.pause();return}_&&(l===0?_.volume=s:b(_,s,l),_.src&&p&&!mangaOpen&&!window.__CHOBITS_OPENING_ACTIVE__&&_.play().catch(()=>{}))},[r,t,e.bgm.src,s,l,p,mangaOpen])',
    )
    source = replace_once(
        source,
        'E.jsx("audio",{id:"currentBgm",src:r?t:e.bgm.src,loop:!0,autoPlay:p},r.toString()+t)',
        'E.jsx("audio",{id:"currentBgm",src:r?t:e.bgm.src,loop:!0,autoPlay:p&&!mangaOpen&&!window.__CHOBITS_OPENING_ACTIVE__},r.toString()+t)',
    )
    source = replace_once(
        source,
        'n&&(n.style.backgroundImage=fD(e),n.classList.toggle("html-body__effect-background--disc-cg",/\\/disc-hd\\/EV_\\d+\\.png$/.test(e)))',
        'n&&(n.style.backgroundImage=fD(e))',
    )
    source = replace_once(
        source,
        'f=e.content.endsWith("/MV_END01_phone60.mp4")?document.getElementById("html-body__ending-video"):null,h=f??document.getElementById("videoContainer");',
        'f=document.getElementById("html-body__ending-video"),h=f??document.getElementById("videoContainer");',
    )
    source = replace_once(source, 'src:e.content,autoPlay:!0,playsInline:!!f',
                          'src:e.content,autoPlay:!0,playsInline:!0')
    source = replace_once(source, '_.play().catch(()=>m()),p||R.events.fullscreenDbClick.on(g)',
                          'detachBg=attachChobitsVideoBackdrop(_,_.parentElement),startChobitsVideo(_,h,m),p||R.events.fullscreenDbClick.on(g)')
    source = replace_once(
        source,
        'let p=Wt(e,"skipOff")??!1,v=!1,g=()=>{};const b=()=>{v=!0,R.events.fullscreenDbClick.off(g);const _=document.getElementById("currentBgm");_&&(_.volume=i.toString());const x=document.getElementById("currentVocal");x&&(x.volume=n.toString()),h&&Qi.render(E.jsx("div",{}),h)},m=()=>{v||(v=!0,R.gameplay.performController.unmountPerform(o))};return g=()=>{m()},{performName:o,duration:1e3*60*60,isHoldOn:!1,startFunction:()=>{Qi.render(E.jsx("div",{className:Sa.videoContainer,onDoubleClick:f?()=>R.events.fullscreenDbClick.emit():void 0,children:E.jsx("video",{className:Sa.fullScreen_video,id:"playVideoElement",src:e.content,autoPlay:!0,playsInline:!0})}),h,()=>{',
        'let p=Wt(e,"skipOff")??!1,v=!1,closing=!1,g=()=>{},detachBg=()=>{};'
        'const clearStageForVideo=()=>{const st=K.getCalculationStageState();'
        'for(const[fk,prop]of[["fig-center","figName"],["fig-left","figNameLeft"],["fig-right","figNameRight"]]){'
        'if(st[prop]!==""){R.gameplay.performController.unmountPerform(`animation-${fk}`,!0),K.removeEffectByTargetId(fk),K.removeAnimationSettingsByTarget(fk);'
        'const off=`${fk}-off`;K.removeAnimationSettingsByTargetOff(off),K.updateAnimationSettings({target:off,key:"exitDuration",value:0}),K.setStage(prop,"");}}'
        'for(const ff of st.freeFigure){if(ff.name!==""){const fk=ff.key;R.gameplay.performController.unmountPerform(`animation-${fk}`,!0),K.removeEffectByTargetId(fk),K.removeAnimationSettingsByTarget(fk);'
        'const off=`${fk}-off`;K.removeAnimationSettingsByTargetOff(off),K.updateAnimationSettings({target:off,key:"exitDuration",value:0}),K.setFreeFigureByKey({...ff,name:""});}}'
        'K.setStage("showText",""),K.setStage("showName",""),K.setStage("miniAvatar","");'
        'K.commit();const ps=R.gameplay.pixiStage;if(ps){for(const obj of[...ps.getFigureObjects()]){ps.removeAnimation(`${obj.key}-softin`),ps.removeAnimation(`${obj.key}-softoff`),ps.removeStageObjectByKey(obj.key);}}},'
        'b=()=>{v=!0,closing=!0,detachBg(),detachBg=()=>{},document.documentElement.classList.remove("chobits-video-active"),R.events.fullscreenDbClick.off(g);const _=document.getElementById("currentBgm");_&&(_.volume=i.toString());const x=document.getElementById("currentVocal");x&&(x.volume=n.toString());const st=K.getCalculationStageState(),ps=R.gameplay.pixiStage;if(ps){for(const obj of[...ps.getFigureObjects()]){const prop={"fig-center":"figName","fig-left":"figNameLeft","fig-right":"figNameRight"}[obj.key];const active=prop?st[prop]!=="":st.freeFigure.some(ff=>ff.key===obj.key&&ff.name!=="");if(!active||obj.key.endsWith("-off")){ps.removeAnimation(`${obj.key}-softin`),ps.removeAnimation(`${obj.key}-softoff`),ps.removeStageObjectByKey(obj.key);}}}h&&Qi.render(E.jsx("div",{}),h)},'
        'm=()=>{if(v||closing)return;closing=!0;const wrap=h==null?void 0:h.firstElementChild;if(wrap&&wrap.classList){wrap.classList.add("chobits-video-fadeout"),setTimeout(()=>{v=!0,R.gameplay.performController.unmountPerform(o)},180);}else{v=!0,R.gameplay.performController.unmountPerform(o);}},'
        'onWrapClick=()=>{if(!h||h.querySelector(".chobits-video-start"))return;const um=h.querySelector(".chobits-video-unmute");if(um){const el=document.getElementById("playVideoElement");el&&(el.muted=!1),um.remove();return}p||m();};'
        'return g=()=>{m()},{performName:o,duration:1e3*60*60,isHoldOn:!1,startFunction:()=>{clearStageForVideo(),document.documentElement.classList.add("chobits-video-active"),Qi.render(E.jsxs("div",{className:`${Sa.videoContainer} chobits-video-fadein chobits-viewport-video-wrap`,onClick:onWrapClick,onDoubleClick:!p?()=>R.events.fullscreenDbClick.emit():void 0,children:[E.jsx("video",{className:Sa.fullScreen_video,id:"playVideoElement",src:e.content,autoPlay:!0,playsInline:!0}),!p&&E.jsx("button",{type:"button",className:"chobits-video-skip",onClick:ev=>{ev.stopPropagation();m();},children:"跳过影片"})]},`${o}:${e.content}`),h,()=>{',
    )
    source = replace_once(
        source,
        'const ce=G.useCallback(()=>{b.current||(b.current=!0,L5("EV_0134.png","EV_OP01「オープニング」",134,"thumb/EV_0134.webp"))},[])',
        'const ce=G.useCallback(()=>{if(b.current)return;b.current=!0;L5("title.png","人形电脑天使心 · 主题视觉",0,"ending/thumb/title.webp");ke.dispatch(AP({name:"00. 序曲 · 原盘标题旋律",url:En("bgm00.ogg",Pr.bgm),series:"原声音乐"}));ke.dispatch(AP({name:"41. 标题旋律 · 温柔微风",url:En("bgm41.ogg",Pr.bgm),series:"原声音乐"}));M8()},[])',
    )
    source = replace_once(
        source,
        'return e.forEach((n,i)=>{if(n.series!=="default"&&!KA(n.url)){const o=r.get(n.series);if(o!==void 0){t[o].resources.push(n);return}r.set(n.series,t.length),t.push({key:`series:${n.series}`,name:n.name,resources:[n]});return}t.push({key:`default:${i}:${n.url}`,name:n.name,resources:[n]})}),t.map(n=>({...n,resources:n.resources.length>1?[...n.resources].sort(DMe):n.resources}))}',
        'return e.forEach((n,i)=>{if(n.series!=="default"&&!KA(n.url)){const o=r.get(n.series);if(o!==void 0){t[o].resources.push(n);return}r.set(n.series,t.length),t.push({key:`series:${n.series}`,name:n.name,resources:[n]});return}t.push({key:`default:${i}:${n.url}`,name:n.name,resources:[n]})}),t.map(n=>({...n,resources:n.resources.length>1?[...n.resources].sort(DMe):n.resources})).sort((A,B)=>((A.resources[0]==null?void 0:A.resources[0].order)??9999)-((B.resources[0]==null?void 0:B.resources[0].order)??9999))}',
    )
    source = replace_once(
        source,
        'const l=39,u=o.value?"80%":"10%",f=n.bgm.length;n.bgm.forEach((b,m)=>{b.url===r&&(a=b.name,s=m)});const h=wo("");a!==i&&a!==h.value&&h.set(a);const p=Br();function v(b){const m=n.bgm[b];h.set(m.name),p(Uy({asset:"titleBgm",value:m.url}))}const g=n.bgm.map(',
        'const l=39,u=o.value?"80%":"10%",bgmList=[...n.bgm].sort((A,B)=>String(A.name??"").localeCompare(String(B.name??""),"zh-Hans-CN")),f=bgmList.length;bgmList.forEach((b,m)=>{b.url===r&&(a=b.name,s=m)});const h=wo("");a!==i&&a!==h.value&&h.set(a);const p=Br();function v(b){const m=bgmList[b];h.set(m.name),p(Uy({asset:"titleBgm",value:m.url}))}const g=bgmList.map(',
    )
    source = replace_once(
        source,
        'if(!R.gameplay.isFastPreview){const m=n.command;R.flowchartManager.recordSentence(r,m===tt.say||m===tt.choose,m===tt.end)}',
        'if(!R.gameplay.isFastPreview){const m=n.command;(m===tt.choose||m===tt.wait)&&R.flowchartManager.requestUnlockCurrentScene(),R.flowchartManager.recordSentence(r,m===tt.say||m===tt.choose,m===tt.end)}',
    )
    source = replace_once(source, 'oCe(),RRe()};', 'oCe()};')
    # Ensure config.txt values (Title_bgm, Title_img, etc.) win over stale IndexedDB globals on reload,
    # while keeping script-managed global variables intact and scrubbing IS leftover EV_0134.
    source = replace_once(
        source,
        'resetUserData:(e,t)=>{const r=Object.keys(e.gameConfigInit).length?{...e.gameConfigInit}:t.payload.gameConfigInit;Object.assign(e,t.payload,{gameConfigInit:r,globalGameVar:{...r,...t.payload.globalGameVar}})}',
        'resetUserData:(e,t)=>{const r=Object.keys(e.gameConfigInit).length?{...e.gameConfigInit}:t.payload.gameConfigInit,managed=new Set(t.payload.scriptManagedGlobalVar??[]),cfg={};for(const k of Object.keys(r))managed.has(k)||(cfg[k]=r[k]);const mergeApp=(a,b)=>{const m=new Map();for(const x of [...(a??[]),...(b??[])])if(x&&x.url&&!String(x.url).includes("EV_0134"))m.set(x.url,x);return[...m.values()]};const app=t.payload.appreciationData?{...t.payload.appreciationData,cg:mergeApp(e.appreciationData&&e.appreciationData.cg,t.payload.appreciationData.cg),bgm:mergeApp(e.appreciationData&&e.appreciationData.bgm,t.payload.appreciationData.bgm)}:e.appreciationData;Object.assign(e,t.payload,{gameConfigInit:r,appreciationData:app,globalGameVar:{...t.payload.globalGameVar,...cfg}})}',
    )
    # Keep compound operators intact when resolving both operands from GameVar.
    source = replace_once(
        source,
        r"e.split(/([+\-*\/()><!]|>=|<=|==|&&|\|\||!=)/g)",
        r"e.split(/(>=|<=|==|!=|&&|\|\||[+\-*\/()><!])/g)",
    )
    for key in ("sceneData:{currentSentenceId:R.sceneManager", "saveScene:{currentSentenceId:this.sceneManager", "sceneData:{currentSentenceId:this.sceneManager"):
        source = replace_once(
            source, key, key.replace("{", "{chobitsSaveVersion: SAVE_VERSION, ", 1),
        )
    source = replace_once(
        source,
        """    const { sceneUrl, sceneName, currentSentenceId, sceneStack, currentLocals } = snapshot;
    manager.lockSceneWrite = true;""",
        """    const { sceneUrl, sceneName, sceneStack, currentLocals } = snapshot;
    let resumeLegacy = false;
    manager.lockSceneWrite = true;""",
    )
    source = replace_once(
        source,
        """        const stage = Et(savedStage);
        // Existing saves point to the statement after the displayed caption.""",
        """        const stage = Et(savedStage);
        const migration = migrateInteractionSave(snapshot, stage, scene, tt);
        const currentSentenceId = migration?.index ?? snapshot.currentSentenceId;
        await migrateInteractionReturns(snapshot, stage, stack,
            async (url, name) => Co(await ia(url), name, url), tt.label);
        if (manager.sceneWritePromise !== operation) return;
        // Existing saves point to the statement after the displayed caption.""",
    )
    source = replace_once(source,
                          "    const operation = ia(sceneUrl).then(source => {",
                          "    const operation = ia(sceneUrl).then(async source => {")
    source = replace_once(source, "        restoreView(stage);",
                          "        window.__chobitsBeforeStageRestore?.();\n        restoreView(stage);\n        resumeLegacy = migration?.resume ?? false;")
    source = replace_once(
        source,
        """            manager.sceneWritePromise = null;
            manager.lockSceneWrite = false;
        }
    });
    manager.sceneWritePromise = operation;
    return operation;
}""",
        """            manager.sceneWritePromise = null;
            manager.lockSceneWrite = false;
            if (resumeLegacy) Ua();
        }
    });
    manager.sceneWritePromise = operation;
    return operation;
}""",
    )
    # Sequence scene/background transitions cleanly: clear stale figures/text on URL
    # change before incoming BG fades in, and auto-advance once the fade settles
    # so standing figures only appear after the transition fade completes.
    source = replace_once(
        source,
        'const t=e.content,r=$e(e,"unlockname")??"",n=$e(e,"series")??"default",'
        'i=cn(e,"order")??0,o=$e(e,"transform");let a=cn(e,"duration")??ny;'
        'const s=cn(e,"enterDuration")??a;a=s;const l=cn(e,"exitDuration")??ny,'
        'u=$e(e,"ease")??"",f=Wt(e,"ignoreDefault")??!1,h=$e(e,"clearFigureIds");'
        'if(h){const M=new Set(h.split(",").map(Z=>Z.trim())),'
        'X=K.getCalculationStageState().freeFigure.filter(Z=>M.has(Z.key));'
        'for(const Z of X){const ne=Z.key;R.gameplay.performController.unmountPerform(`animation-${ne}`,!0),'
        'K.removeEffectByTargetId(ne),K.removeAnimationSettingsByTarget(ne);const ce=`${ne}-off`;'
        'K.removeAnimationSettingsByTargetOff(ce),K.updateAnimationSettings({target:ce,key:"exitDuration",value:0}),'
        'K.setFreeFigureByKey({...Z,name:""})}}const p=ke.dispatch;'
        'if(r!==""){p(x_({name:r,url:t,series:n,order:i}));const M=ke.getState().userData;'
        'Xn.setItem(R.gameKey,M).then(()=>{})}const v=K.getCalculationStageState().bgName!==e.content;',
        'const t=e.content,r=$e(e,"unlockname")??"",n=$e(e,"series")??"default",'
        'i=cn(e,"order")??0,o=$e(e,"transform");let a=cn(e,"duration")??ny;'
        'const s=cn(e,"enterDuration")??a;a=s;const l=cn(e,"exitDuration")??ny,'
        'u=$e(e,"ease")??"",f=Wt(e,"ignoreDefault")??!1,h=$e(e,"clearFigureIds");'
        'const v=K.getCalculationStageState().bgName!==e.content,isNextBg=Wt(e,"next")??!1;'
        'if(h){const M=new Set(h.split(",").map(Z=>Z.trim())),'
        'X=K.getCalculationStageState().freeFigure.filter(Z=>M.has(Z.key));'
        'for(const Z of X){const ne=Z.key;R.gameplay.performController.unmountPerform(`animation-${ne}`,!0),'
        'K.removeEffectByTargetId(ne),K.removeAnimationSettingsByTarget(ne);const ce=`${ne}-off`;'
        'K.removeAnimationSettingsByTargetOff(ce),K.updateAnimationSettings({target:ce,key:"exitDuration",value:140}),'
        'K.setFreeFigureByKey({...Z,name:""})}'
        'const slotMap={"fig-center":"figName","fig-left":"figNameLeft","fig-right":"figNameRight"};'
        'for(const ne of M){const prop=slotMap[ne];'
        'if(prop&&K.getCalculationStageState()[prop]!==""){'
        'R.gameplay.performController.unmountPerform(`animation-${ne}`,!0),'
        'K.removeEffectByTargetId(ne),K.removeAnimationSettingsByTarget(ne);const ce=`${ne}-off`;'
        'K.removeAnimationSettingsByTargetOff(ce),K.updateAnimationSettings({target:ce,key:"exitDuration",value:140}),'
        'K.setStage(prop,"")}}}'
        'if(v&&!isNextBg){K.setStage("showText","");K.setStage("showName","");K.setStage("miniAvatar","");}'
        'const p=ke.dispatch;'
        'if(r!==""){p(x_({name:r,url:t,series:n,order:i}));const M=ke.getState().userData;'
        'Xn.setItem(R.gameKey,M).then(()=>{})}',
    )
    source = replace_once(
        source,
        'return{performName:w?"animation-bg-main":`bg-main-${e.content}`,duration:a,isHoldOn:!1,'
        'startFunction:()=>{var X;if(!O||R.gameplay.skipAnimation)return;const M=Cf(O,"bg-main",B);'
        '(X=R.gameplay.pixiStage)==null||X.registerAnimation(M,L,"bg-main")},'
        'stopFunction:()=>{var M;(M=R.gameplay.pixiStage)==null||M.removeAnimation(L)},'
        'blockingNext:()=>!1,blockingAuto:()=>!0}};',
        'return{performName:w?"animation-bg-main":`bg-main-${e.content}`,duration:w?a:0,isHoldOn:!1,'
        'startFunction:()=>{var X;if(!O||R.gameplay.skipAnimation)return;const M=Cf(O,"bg-main",B);'
        '(X=R.gameplay.pixiStage)==null||X.registerAnimation(M,L,"bg-main")},'
        'stopFunction:()=>{var M;(M=R.gameplay.pixiStage)==null||M.removeAnimation(L)},'
        'blockingNext:()=>!1,blockingAuto:()=>!0,goNextWhenOver:!isNextBg}};',
    )
    source = replace_once(
        source,
        """function pA(e,t,r){const n=R.gameplay.pixiStage;if(!n)return;if(e.isExiting=!0,n.removeAnimation(t),r||R.gameplay.skipAnimation||
        K.getCalculationStageState().animationSettings.some(setting =>
            setting.target === e.key + "-off" && setting.exitDuration === 0)){J.debug("快速模式，立刻关闭立绘"),n.removeStageObjectByKey(e.key);return}const i=e.key,o=i+"-off";e.key=i+String(new Date().getTime())+"-off";const a=e.key;n.removeStageObjectByKey(i);const s=a+"-softoff",{duration:l,animation:u}=J$(o,!1,a);n.registerAnimation(u,s,a),setTimeout(()=>{n.removeAnimation(s),n.removeStageObjectByKey(a)},l)}""",
        """function pA(e,t,r){const n=R.gameplay.pixiStage;if(!n)return;const st=K.getCalculationStageState();if(e.isExiting=!0,n.removeAnimation(t),r||R.gameplay.skipAnimation||st.animationSettings.some(setting=>setting.target===e.key+"-off"&&setting.exitDuration===0)){J.debug("快速模式，立刻关闭立绘"),n.removeStageObjectByKey(e.key);return}const i=e.key,o=i+"-off";e.key=i+String(new Date().getTime())+"-off";const a=e.key;n.removeStageObjectByKey(i);for(const obj of[...n.getFigureObjects()]){if(obj.key!==a&&obj.key.startsWith(i)&&obj.key.endsWith("-off")){n.removeAnimation(`${obj.key}-softoff`),n.removeStageObjectByKey(obj.key);}}const s=a+"-softoff",{duration:l,animation:u}=J$(o,!1,a);n.registerAnimation(u,s,a),setTimeout(()=>{n.removeAnimation(s),n.removeStageObjectByKey(a)},l)}""",
    )
    # Portal mobile BottomControlPanel onto document.body at 1:1 viewport scale (matching IS)
    source = replace_once(
        source,
        'let u=l?32:42,f=l||s?"125%":"150%";!l&&s&&(f="125%",u=40);',
        'let u=l?18:42,f=l?"15px":(s?"125%":"150%");!l&&s&&(f="125%",u=40);',
    )
    # Gate vocal lip-sync on speaker ownership, prevent async zombie intervals, and close mouth in silence.
    source = replace_once(
        source,
        'let p=!1,v,g;const b=m=>{m&&J.warn("Vocal play was blocked by browser autoplay policy or audio activation state.",m),p=!0,R.gameplay.performController.unmountPerform(t)};'
        'return{performName:t,duration:1e3*60*60,isHoldOn:!1,skipNextCollect:!0,'
        'startFunction:()=>{v=setTimeout(async()=>{const m=document.getElementById("currentVocal");if(m===null){p=!0;return}m.currentTime=0,a=a||`fig-${o}`;'
        'const _=l.find(x=>x.targetId===a);if(_){qTe();const x=s.find(T=>T.key===a);if(x&&(o=x.basePosition),await WTe()&&Nt.audioContext){'
        'Nt.analyser||(Nt.analyser=Nt.audioContext.createAnalyser(),Nt.analyser.fftSize=256),u=Nt.analyser.frequencyBinCount,Nt.dataArray=new Uint8Array(u);'
        'const T=document.getElementById("currentVocal");(!Nt.source||Nt.source.mediaElement!==T)&&(Nt.source&&Nt.source.disconnect(),Nt.source=Nt.audioContext.createMediaElementSource(T),Nt.source.connect(Nt.analyser)),'
        'Nt.analyser.connect(Nt.audioContext.destination),Nt.audioLevelInterval=setInterval(()=>{const P=KTe(Nt.analyser,Nt.dataArray,u),{OPEN_THRESHOLD:O,HALF_OPEN_THRESHOLD:B}=XTe(P);'
        'uA({audioLevel:P,OPEN_THRESHOLD:O,HALF_OPEN_THRESHOLD:B,currentMouthValue:f,lerpSpeed:h,key:a,animationItem:_,pos:o})},50)}'
        'else J.warn("AudioContext is not ready, skip lip-sync analyzer for this vocal.");const w=Date.now()+1e4;YTe({key:a,animationItem:_,pos:o,animationEndTime:w}),g=setTimeout(()=>{clearTimeout(Nt.blinkTimerID)},1e4)}'
        'm.play().catch(b),m.onended=()=>{b()}},1)},'
        'stopFunction:()=>{v&&clearTimeout(v),g&&clearTimeout(g),clearInterval(Nt.audioLevelInterval);const m=document.getElementById("currentVocal");m&&(m.pause(),m.onended=null),'
        'a=a||`fig-${o}`;const _=l.find(x=>x.targetId===a);uA({audioLevel:0,OPEN_THRESHOLD:1,HALF_OPEN_THRESHOLD:1,currentMouthValue:f,lerpSpeed:h,key:a,animationItem:_,pos:o}),clearTimeout(Nt.blinkTimerID)}',
        'let p=!1,stopped=!1,playSettled=!1,v,g;'
        'const resolveFigUrl=(st,key)=>{var f0;return key==="fig-left"?st.figNameLeft:key==="fig-right"?st.figNameRight:key==="fig-center"?st.figName:((f0=s.find(T=>T.key===key))==null?void 0:f0.name)??""};'
        'const resetMouth=key=>{const _=l.find(x=>x.targetId===key);uA({audioLevel:0,OPEN_THRESHOLD:1,HALF_OPEN_THRESHOLD:1,currentMouthValue:0,lerpSpeed:1,key,animationItem:_,pos:o})};'
        'const b=m=>{if(stopped)return;m&&J.warn("Vocal play was blocked by browser autoplay policy or audio activation state.",m),p=!0,clearInterval(Nt.audioLevelInterval),resetMouth(a||`fig-${o}`),R.gameplay.performController.unmountPerform(t)};'
        'return{performName:t,duration:1e3*60*60,isHoldOn:!1,skipNextCollect:!0,'
        'startFunction:()=>{v=setTimeout(async()=>{if(stopped)return;const m=document.getElementById("currentVocal");if(m===null){p=!0;return}'
        'm.currentTime=0,a=a||`fig-${o}`;clearInterval(Nt.audioLevelInterval),clearTimeout(Nt.blinkTimerID);'
        'const _=l.find(x=>x.targetId===a),curSt=K.getCalculationStageState(),allowMouth=!!_&&chobitsFigureAllowsLipSync(resolveFigUrl(curSt,a),e.content,curSt.showName);'
        'if(_){const x=s.find(T=>T.key===a);x&&(o=x.basePosition);allowMouth?qTe():resetMouth(a);'
        'if(allowMouth){if(await WTe()&&Nt.audioContext&&!stopped){'
        'Nt.analyser||(Nt.analyser=Nt.audioContext.createAnalyser(),Nt.analyser.fftSize=256),u=Nt.analyser.frequencyBinCount,Nt.dataArray=new Uint8Array(u);'
        'const T=document.getElementById("currentVocal");(!Nt.source||Nt.source.mediaElement!==T)&&(Nt.source&&Nt.source.disconnect(),Nt.source=Nt.audioContext.createMediaElementSource(T),Nt.source.connect(Nt.analyser)),'
        'Nt.analyser.connect(Nt.audioContext.destination),clearInterval(Nt.audioLevelInterval),'
        'Nt.audioLevelInterval=setInterval(()=>{if(stopped||m.ended||(playSettled&&m.paused)){clearInterval(Nt.audioLevelInterval),resetMouth(a);return}'
        'const P=KTe(Nt.analyser,Nt.dataArray,u),eff=P<8?0:P,{OPEN_THRESHOLD:O,HALF_OPEN_THRESHOLD:B}=XTe(eff);'
        'uA({audioLevel:eff,OPEN_THRESHOLD:Math.max(O,18),HALF_OPEN_THRESHOLD:Math.max(B,10),currentMouthValue:f,lerpSpeed:h,key:a,animationItem:_,pos:o})},50)}'
        'else if(!stopped)J.warn("AudioContext is not ready, skip lip-sync analyzer for this vocal.");}'
        'if(stopped)return;const w=Date.now()+1e4;YTe({key:a,animationItem:_,pos:o,animationEndTime:w}),g=setTimeout(()=>{clearTimeout(Nt.blinkTimerID)},1e4)}'
        'if(!stopped){playSettled=!1,m.play().then(()=>{playSettled=!0}).catch(b),m.onended=()=>{b()}}},1)},'
        'stopFunction:()=>{stopped=!0,v&&clearTimeout(v),g&&clearTimeout(g),clearInterval(Nt.audioLevelInterval),clearTimeout(Nt.blinkTimerID);'
        'const m=document.getElementById("currentVocal");m&&(m.pause(),m.onended=null),a=a||`fig-${o}`,resetMouth(a)}',
    )
    source = replace_once(
        source,
        'const f=!i&&(a!==""||o!==""),h=f?ZTe(o,a):void 0,',
        'const tgtKey=a||`fig-${o}`,tgtUrl=tgtKey==="fig-left"?t.figNameLeft:tgtKey==="fig-right"?t.figNameRight:tgtKey==="fig-center"?t.figName:(t.freeFigure.find(ff=>ff.key===tgtKey)?.name??""),'
        'f=!i&&(a!==""||o!=="")&&chobitsFigureAllowsLipSync(tgtUrl,e.content,t.showName),h=f?ZTe(o,a):void 0,',
    )
    source = replace_once(
        source,
        'return E.jsx(E.Fragment,{children:g.showTextBox&&_.enableFilm===""&&E.jsxs("div",{className:Ue.main,style:{visibility:g.controlsVisibility?"visible":"hidden"},children:[',
        'const showPanel=g.showTextBox&&_.enableFilm===""&&(!l||(!g.showTitle&&!g.showMenuPanel&&!g.showBacklog&&!g.showGlobalDialog&&!g.showMangaReader&&!g.showPanicOverlay&&!g.showExtra&&!_.isDisableTextbox)),'
        'panel=E.jsx(E.Fragment,{children:showPanel&&E.jsxs("div",{className:Ue.main,style:{visibility:g.controlsVisibility?"visible":"hidden"},children:[',
    )
    source = replace_once(
        source,
        ',E.jsx("span",{className:Ue.singleButton,style:{fontSize:f},onClick:()=>{lEe(),i()},onMouseEnter:n,children:g.showControls?E.jsx(yNe,{className:Ue.button,theme:"outline",size:u,fill:"#f5f5f7",strokeWidth:t}):E.jsx(PNe,{className:Ue.button,theme:"outline",size:u,fill:"#f5f5f7",strokeWidth:t})})]})})}',
        ',!l&&E.jsx("span",{className:Ue.singleButton,style:{fontSize:f},onClick:()=>{lEe(),i()},onMouseEnter:n,children:g.showControls?E.jsx(yNe,{className:Ue.button,theme:"outline",size:u,fill:"#f5f5f7",strokeWidth:t}):E.jsx(PNe,{className:Ue.button,theme:"outline",size:u,fill:"#f5f5f7",strokeWidth:t})})]})});return l?KT.createPortal(panel,document.body):panel}',
    )
    source = replace_once(
        source,
        ',E.jsxs("div",{className:Me.controlHints,children:[E.jsx("span",{children:"← 左侧上一页"}),E.jsx("span",{children:"轻触中央开关菜单 · 双击/双指缩放"}),E.jsx("span",{children:"右侧下一页 →"})]})',
        '',
    )
    hooks = (TOOLS / "engine_hooks.js").read_text(encoding="utf-8")
    return (source.rstrip() + "\n\n" + hooks).encode("utf-8")


def build_modules(base: Path) -> dict[str, bytes]:
    # Older Service Workers already cache the upstream URLs as immutable.
    # Give every rewritten module its own URL outside that cache pattern.
    names = {BASE_ENTRY: ENTRY}
    modules = {ENTRY: build(base.read_bytes())}
    for original, (filename, digest) in CHUNKS.items():
        data = base.with_name(original).read_bytes()
        if sha256(data) != digest:
            raise ValueError(f"Unexpected IS WebGAL chunk SHA-256: {original}")
        names[original] = filename
        modules[filename] = data

    for filename, source in modules.items():
        for original, new_name in names.items():
            source = source.replace(f"./{original}".encode(), f"./{new_name}".encode())
        modules[filename] = source
    return modules


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path, help="IS dist/assets/index-DTMOf1_E.js")
    parser.add_argument("--check", action="store_true", help="compare with the published modules")
    args = parser.parse_args()
    if f'src="./assets/{ENTRY}"' not in (WEBGAL / "index.html").read_text(encoding="utf-8"):
        parser.exit(1, f"index.html does not refer to {ENTRY}\n")
    modules = build_modules(args.base)
    for filename, data in modules.items():
        path = WEBGAL / "assets" / filename
        if args.check:
            if not path.is_file() or data != path.read_bytes():
                parser.exit(1, f"{path} differs from the rebuilt module\n")
        else:
            path.write_bytes(data)
        print(f"{filename}  sha256={sha256(data)}")


if __name__ == "__main__":
    main()
