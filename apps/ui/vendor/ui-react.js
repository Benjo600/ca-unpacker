var CAUiReact=(function(He){"use strict";var uc={exports:{}},Qn={};/**
 * @license React
 * react-jsx-runtime.production.js
 *
 * Copyright (c) Meta Platforms, Inc. and affiliates.
 *
 * This source code is licensed under the MIT license found in the
 * LICENSE file in the root directory of this source tree.
 */var Nr;function Wd(){if(Nr)return Qn;Nr=1;var i=Symbol.for("react.transitional.element"),v=Symbol.for("react.fragment");function b(f,z,X){var M=null;if(X!==void 0&&(M=""+X),z.key!==void 0&&(M=""+z.key),"key"in z){X={};for(var K in z)K!=="key"&&(X[K]=z[K])}else X=z;return z=X.ref,{$$typeof:i,type:f,key:M,ref:z!==void 0?z:null,props:X}}return Qn.Fragment=v,Qn.jsx=b,Qn.jsxs=b,Qn}var zr;function Fd(){return zr||(zr=1,uc.exports=Wd()),uc.exports}var s=Fd(),cc={exports:{}},Zn={},ic={exports:{}},rc={};/**
 * @license React
 * scheduler.production.js
 *
 * Copyright (c) Meta Platforms, Inc. and affiliates.
 *
 * This source code is licensed under the MIT license found in the
 * LICENSE file in the root directory of this source tree.
 */var Rr;function Pd(){return Rr||(Rr=1,(function(i){function v(O,Q){var A=O.length;O.push(Q);e:for(;0<A;){var G=A-1>>>1,d=O[G];if(0<z(d,Q))O[G]=Q,O[A]=d,A=G;else break e}}function b(O){return O.length===0?null:O[0]}function f(O){if(O.length===0)return null;var Q=O[0],A=O.pop();if(A!==Q){O[0]=A;e:for(var G=0,d=O.length,N=d>>>1;G<N;){var B=2*(G+1)-1,D=O[B],j=B+1,ne=O[j];if(0>z(D,A))j<d&&0>z(ne,D)?(O[G]=ne,O[j]=A,G=j):(O[G]=D,O[B]=A,G=B);else if(j<d&&0>z(ne,A))O[G]=ne,O[j]=A,G=j;else break e}}return Q}function z(O,Q){var A=O.sortIndex-Q.sortIndex;return A!==0?A:O.id-Q.id}if(i.unstable_now=void 0,typeof performance=="object"&&typeof performance.now=="function"){var X=performance;i.unstable_now=function(){return X.now()}}else{var M=Date,K=M.now();i.unstable_now=function(){return M.now()-K}}var R=[],y=[],Z=1,J=null,ae=3,ue=!1,he=!1,ce=!1,me=typeof setTimeout=="function"?setTimeout:null,Te=typeof clearTimeout=="function"?clearTimeout:null,fe=typeof setImmediate<"u"?setImmediate:null;function Me(O){for(var Q=b(y);Q!==null;){if(Q.callback===null)f(y);else if(Q.startTime<=O)f(y),Q.sortIndex=Q.expirationTime,v(R,Q);else break;Q=b(y)}}function Ge(O){if(ce=!1,Me(O),!he)if(b(R)!==null)he=!0,_e();else{var Q=b(y);Q!==null&&De(Ge,Q.startTime-O)}}var q=!1,Ne=-1,Le=5,it=-1;function H(){return!(i.unstable_now()-it<Le)}function P(){if(q){var O=i.unstable_now();it=O;var Q=!0;try{e:{he=!1,ce&&(ce=!1,Te(Ne),Ne=-1),ue=!0;var A=ae;try{t:{for(Me(O),J=b(R);J!==null&&!(J.expirationTime>O&&H());){var G=J.callback;if(typeof G=="function"){J.callback=null,ae=J.priorityLevel;var d=G(J.expirationTime<=O);if(O=i.unstable_now(),typeof d=="function"){J.callback=d,Me(O),Q=!0;break t}J===b(R)&&f(R),Me(O)}else f(R);J=b(R)}if(J!==null)Q=!0;else{var N=b(y);N!==null&&De(Ge,N.startTime-O),Q=!1}}break e}finally{J=null,ae=A,ue=!1}Q=void 0}}finally{Q?Xe():q=!1}}}var Xe;if(typeof fe=="function")Xe=function(){fe(P)};else if(typeof MessageChannel<"u"){var de=new MessageChannel,et=de.port2;de.port1.onmessage=P,Xe=function(){et.postMessage(null)}}else Xe=function(){me(P,0)};function _e(){q||(q=!0,Xe())}function De(O,Q){Ne=me(function(){O(i.unstable_now())},Q)}i.unstable_IdlePriority=5,i.unstable_ImmediatePriority=1,i.unstable_LowPriority=4,i.unstable_NormalPriority=3,i.unstable_Profiling=null,i.unstable_UserBlockingPriority=2,i.unstable_cancelCallback=function(O){O.callback=null},i.unstable_continueExecution=function(){he||ue||(he=!0,_e())},i.unstable_forceFrameRate=function(O){0>O||125<O?console.error("forceFrameRate takes a positive int between 0 and 125, forcing frame rates higher than 125 fps is not supported"):Le=0<O?Math.floor(1e3/O):5},i.unstable_getCurrentPriorityLevel=function(){return ae},i.unstable_getFirstCallbackNode=function(){return b(R)},i.unstable_next=function(O){switch(ae){case 1:case 2:case 3:var Q=3;break;default:Q=ae}var A=ae;ae=Q;try{return O()}finally{ae=A}},i.unstable_pauseExecution=function(){},i.unstable_requestPaint=function(){},i.unstable_runWithPriority=function(O,Q){switch(O){case 1:case 2:case 3:case 4:case 5:break;default:O=3}var A=ae;ae=O;try{return Q()}finally{ae=A}},i.unstable_scheduleCallback=function(O,Q,A){var G=i.unstable_now();switch(typeof A=="object"&&A!==null?(A=A.delay,A=typeof A=="number"&&0<A?G+A:G):A=G,O){case 1:var d=-1;break;case 2:d=250;break;case 5:d=1073741823;break;case 4:d=1e4;break;default:d=5e3}return d=A+d,O={id:Z++,callback:Q,priorityLevel:O,startTime:A,expirationTime:d,sortIndex:-1},A>G?(O.sortIndex=A,v(y,O),b(R)===null&&O===b(y)&&(ce?(Te(Ne),Ne=-1):ce=!0,De(Ge,A-G))):(O.sortIndex=d,v(R,O),he||ue||(he=!0,_e())),O},i.unstable_shouldYield=H,i.unstable_wrapCallback=function(O){var Q=ae;return function(){var A=ae;ae=Q;try{return O.apply(this,arguments)}finally{ae=A}}}})(rc)),rc}var Or;function Id(){return Or||(Or=1,ic.exports=Pd()),ic.exports}var sc={exports:{}},W={};/**
 * @license React
 * react.production.js
 *
 * Copyright (c) Meta Platforms, Inc. and affiliates.
 *
 * This source code is licensed under the MIT license found in the
 * LICENSE file in the root directory of this source tree.
 */var Mr;function eh(){if(Mr)return W;Mr=1;var i=Symbol.for("react.transitional.element"),v=Symbol.for("react.portal"),b=Symbol.for("react.fragment"),f=Symbol.for("react.strict_mode"),z=Symbol.for("react.profiler"),X=Symbol.for("react.consumer"),M=Symbol.for("react.context"),K=Symbol.for("react.forward_ref"),R=Symbol.for("react.suspense"),y=Symbol.for("react.memo"),Z=Symbol.for("react.lazy"),J=Symbol.iterator;function ae(d){return d===null||typeof d!="object"?null:(d=J&&d[J]||d["@@iterator"],typeof d=="function"?d:null)}var ue={isMounted:function(){return!1},enqueueForceUpdate:function(){},enqueueReplaceState:function(){},enqueueSetState:function(){}},he=Object.assign,ce={};function me(d,N,B){this.props=d,this.context=N,this.refs=ce,this.updater=B||ue}me.prototype.isReactComponent={},me.prototype.setState=function(d,N){if(typeof d!="object"&&typeof d!="function"&&d!=null)throw Error("takes an object of state variables to update or a function which returns an object of state variables.");this.updater.enqueueSetState(this,d,N,"setState")},me.prototype.forceUpdate=function(d){this.updater.enqueueForceUpdate(this,d,"forceUpdate")};function Te(){}Te.prototype=me.prototype;function fe(d,N,B){this.props=d,this.context=N,this.refs=ce,this.updater=B||ue}var Me=fe.prototype=new Te;Me.constructor=fe,he(Me,me.prototype),Me.isPureReactComponent=!0;var Ge=Array.isArray,q={H:null,A:null,T:null,S:null},Ne=Object.prototype.hasOwnProperty;function Le(d,N,B,D,j,ne){return B=ne.ref,{$$typeof:i,type:d,key:N,ref:B!==void 0?B:null,props:ne}}function it(d,N){return Le(d.type,N,void 0,void 0,void 0,d.props)}function H(d){return typeof d=="object"&&d!==null&&d.$$typeof===i}function P(d){var N={"=":"=0",":":"=2"};return"$"+d.replace(/[=:]/g,function(B){return N[B]})}var Xe=/\/+/g;function de(d,N){return typeof d=="object"&&d!==null&&d.key!=null?P(""+d.key):N.toString(36)}function et(){}function _e(d){switch(d.status){case"fulfilled":return d.value;case"rejected":throw d.reason;default:switch(typeof d.status=="string"?d.then(et,et):(d.status="pending",d.then(function(N){d.status==="pending"&&(d.status="fulfilled",d.value=N)},function(N){d.status==="pending"&&(d.status="rejected",d.reason=N)})),d.status){case"fulfilled":return d.value;case"rejected":throw d.reason}}throw d}function De(d,N,B,D,j){var ne=typeof d;(ne==="undefined"||ne==="boolean")&&(d=null);var $=!1;if(d===null)$=!0;else switch(ne){case"bigint":case"string":case"number":$=!0;break;case"object":switch(d.$$typeof){case i:case v:$=!0;break;case Z:return $=d._init,De($(d._payload),N,B,D,j)}}if($)return j=j(d),$=D===""?"."+de(d,0):D,Ge(j)?(B="",$!=null&&(B=$.replace(Xe,"$&/")+"/"),De(j,N,B,"",function(Ee){return Ee})):j!=null&&(H(j)&&(j=it(j,B+(j.key==null||d&&d.key===j.key?"":(""+j.key).replace(Xe,"$&/")+"/")+$)),N.push(j)),1;$=0;var Qe=D===""?".":D+":";if(Ge(d))for(var re=0;re<d.length;re++)D=d[re],ne=Qe+de(D,re),$+=De(D,N,B,ne,j);else if(re=ae(d),typeof re=="function")for(d=re.call(d),re=0;!(D=d.next()).done;)D=D.value,ne=Qe+de(D,re++),$+=De(D,N,B,ne,j);else if(ne==="object"){if(typeof d.then=="function")return De(_e(d),N,B,D,j);throw N=String(d),Error("Objects are not valid as a React child (found: "+(N==="[object Object]"?"object with keys {"+Object.keys(d).join(", ")+"}":N)+"). If you meant to render a collection of children, use an array instead.")}return $}function O(d,N,B){if(d==null)return d;var D=[],j=0;return De(d,D,"","",function(ne){return N.call(B,ne,j++)}),D}function Q(d){if(d._status===-1){var N=d._result;N=N(),N.then(function(B){(d._status===0||d._status===-1)&&(d._status=1,d._result=B)},function(B){(d._status===0||d._status===-1)&&(d._status=2,d._result=B)}),d._status===-1&&(d._status=0,d._result=N)}if(d._status===1)return d._result.default;throw d._result}var A=typeof reportError=="function"?reportError:function(d){if(typeof window=="object"&&typeof window.ErrorEvent=="function"){var N=new window.ErrorEvent("error",{bubbles:!0,cancelable:!0,message:typeof d=="object"&&d!==null&&typeof d.message=="string"?String(d.message):String(d),error:d});if(!window.dispatchEvent(N))return}else if(typeof process=="object"&&typeof process.emit=="function"){process.emit("uncaughtException",d);return}console.error(d)};function G(){}return W.Children={map:O,forEach:function(d,N,B){O(d,function(){N.apply(this,arguments)},B)},count:function(d){var N=0;return O(d,function(){N++}),N},toArray:function(d){return O(d,function(N){return N})||[]},only:function(d){if(!H(d))throw Error("React.Children.only expected to receive a single React element child.");return d}},W.Component=me,W.Fragment=b,W.Profiler=z,W.PureComponent=fe,W.StrictMode=f,W.Suspense=R,W.__CLIENT_INTERNALS_DO_NOT_USE_OR_WARN_USERS_THEY_CANNOT_UPGRADE=q,W.act=function(){throw Error("act(...) is not supported in production builds of React.")},W.cache=function(d){return function(){return d.apply(null,arguments)}},W.cloneElement=function(d,N,B){if(d==null)throw Error("The argument must be a React element, but you passed "+d+".");var D=he({},d.props),j=d.key,ne=void 0;if(N!=null)for($ in N.ref!==void 0&&(ne=void 0),N.key!==void 0&&(j=""+N.key),N)!Ne.call(N,$)||$==="key"||$==="__self"||$==="__source"||$==="ref"&&N.ref===void 0||(D[$]=N[$]);var $=arguments.length-2;if($===1)D.children=B;else if(1<$){for(var Qe=Array($),re=0;re<$;re++)Qe[re]=arguments[re+2];D.children=Qe}return Le(d.type,j,void 0,void 0,ne,D)},W.createContext=function(d){return d={$$typeof:M,_currentValue:d,_currentValue2:d,_threadCount:0,Provider:null,Consumer:null},d.Provider=d,d.Consumer={$$typeof:X,_context:d},d},W.createElement=function(d,N,B){var D,j={},ne=null;if(N!=null)for(D in N.key!==void 0&&(ne=""+N.key),N)Ne.call(N,D)&&D!=="key"&&D!=="__self"&&D!=="__source"&&(j[D]=N[D]);var $=arguments.length-2;if($===1)j.children=B;else if(1<$){for(var Qe=Array($),re=0;re<$;re++)Qe[re]=arguments[re+2];j.children=Qe}if(d&&d.defaultProps)for(D in $=d.defaultProps,$)j[D]===void 0&&(j[D]=$[D]);return Le(d,ne,void 0,void 0,null,j)},W.createRef=function(){return{current:null}},W.forwardRef=function(d){return{$$typeof:K,render:d}},W.isValidElement=H,W.lazy=function(d){return{$$typeof:Z,_payload:{_status:-1,_result:d},_init:Q}},W.memo=function(d,N){return{$$typeof:y,type:d,compare:N===void 0?null:N}},W.startTransition=function(d){var N=q.T,B={};q.T=B;try{var D=d(),j=q.S;j!==null&&j(B,D),typeof D=="object"&&D!==null&&typeof D.then=="function"&&D.then(G,A)}catch(ne){A(ne)}finally{q.T=N}},W.unstable_useCacheRefresh=function(){return q.H.useCacheRefresh()},W.use=function(d){return q.H.use(d)},W.useActionState=function(d,N,B){return q.H.useActionState(d,N,B)},W.useCallback=function(d,N){return q.H.useCallback(d,N)},W.useContext=function(d){return q.H.useContext(d)},W.useDebugValue=function(){},W.useDeferredValue=function(d,N){return q.H.useDeferredValue(d,N)},W.useEffect=function(d,N){return q.H.useEffect(d,N)},W.useId=function(){return q.H.useId()},W.useImperativeHandle=function(d,N,B){return q.H.useImperativeHandle(d,N,B)},W.useInsertionEffect=function(d,N){return q.H.useInsertionEffect(d,N)},W.useLayoutEffect=function(d,N){return q.H.useLayoutEffect(d,N)},W.useMemo=function(d,N){return q.H.useMemo(d,N)},W.useOptimistic=function(d,N){return q.H.useOptimistic(d,N)},W.useReducer=function(d,N,B){return q.H.useReducer(d,N,B)},W.useRef=function(d){return q.H.useRef(d)},W.useState=function(d){return q.H.useState(d)},W.useSyncExternalStore=function(d,N,B){return q.H.useSyncExternalStore(d,N,B)},W.useTransition=function(){return q.H.useTransition()},W.version="19.0.0",W}var jr;function oc(){return jr||(jr=1,sc.exports=eh()),sc.exports}var fc={exports:{}},Ie={};/**
 * @license React
 * react-dom.production.js
 *
 * Copyright (c) Meta Platforms, Inc. and affiliates.
 *
 * This source code is licensed under the MIT license found in the
 * LICENSE file in the root directory of this source tree.
 */var Dr;function th(){if(Dr)return Ie;Dr=1;var i=oc();function v(R){var y="https://react.dev/errors/"+R;if(1<arguments.length){y+="?args[]="+encodeURIComponent(arguments[1]);for(var Z=2;Z<arguments.length;Z++)y+="&args[]="+encodeURIComponent(arguments[Z])}return"Minified React error #"+R+"; visit "+y+" for the full message or use the non-minified dev environment for full errors and additional helpful warnings."}function b(){}var f={d:{f:b,r:function(){throw Error(v(522))},D:b,C:b,L:b,m:b,X:b,S:b,M:b},p:0,findDOMNode:null},z=Symbol.for("react.portal");function X(R,y,Z){var J=3<arguments.length&&arguments[3]!==void 0?arguments[3]:null;return{$$typeof:z,key:J==null?null:""+J,children:R,containerInfo:y,implementation:Z}}var M=i.__CLIENT_INTERNALS_DO_NOT_USE_OR_WARN_USERS_THEY_CANNOT_UPGRADE;function K(R,y){if(R==="font")return"";if(typeof y=="string")return y==="use-credentials"?y:""}return Ie.__DOM_INTERNALS_DO_NOT_USE_OR_WARN_USERS_THEY_CANNOT_UPGRADE=f,Ie.createPortal=function(R,y){var Z=2<arguments.length&&arguments[2]!==void 0?arguments[2]:null;if(!y||y.nodeType!==1&&y.nodeType!==9&&y.nodeType!==11)throw Error(v(299));return X(R,y,null,Z)},Ie.flushSync=function(R){var y=M.T,Z=f.p;try{if(M.T=null,f.p=2,R)return R()}finally{M.T=y,f.p=Z,f.d.f()}},Ie.preconnect=function(R,y){typeof R=="string"&&(y?(y=y.crossOrigin,y=typeof y=="string"?y==="use-credentials"?y:"":void 0):y=null,f.d.C(R,y))},Ie.prefetchDNS=function(R){typeof R=="string"&&f.d.D(R)},Ie.preinit=function(R,y){if(typeof R=="string"&&y&&typeof y.as=="string"){var Z=y.as,J=K(Z,y.crossOrigin),ae=typeof y.integrity=="string"?y.integrity:void 0,ue=typeof y.fetchPriority=="string"?y.fetchPriority:void 0;Z==="style"?f.d.S(R,typeof y.precedence=="string"?y.precedence:void 0,{crossOrigin:J,integrity:ae,fetchPriority:ue}):Z==="script"&&f.d.X(R,{crossOrigin:J,integrity:ae,fetchPriority:ue,nonce:typeof y.nonce=="string"?y.nonce:void 0})}},Ie.preinitModule=function(R,y){if(typeof R=="string")if(typeof y=="object"&&y!==null){if(y.as==null||y.as==="script"){var Z=K(y.as,y.crossOrigin);f.d.M(R,{crossOrigin:Z,integrity:typeof y.integrity=="string"?y.integrity:void 0,nonce:typeof y.nonce=="string"?y.nonce:void 0})}}else y==null&&f.d.M(R)},Ie.preload=function(R,y){if(typeof R=="string"&&typeof y=="object"&&y!==null&&typeof y.as=="string"){var Z=y.as,J=K(Z,y.crossOrigin);f.d.L(R,Z,{crossOrigin:J,integrity:typeof y.integrity=="string"?y.integrity:void 0,nonce:typeof y.nonce=="string"?y.nonce:void 0,type:typeof y.type=="string"?y.type:void 0,fetchPriority:typeof y.fetchPriority=="string"?y.fetchPriority:void 0,referrerPolicy:typeof y.referrerPolicy=="string"?y.referrerPolicy:void 0,imageSrcSet:typeof y.imageSrcSet=="string"?y.imageSrcSet:void 0,imageSizes:typeof y.imageSizes=="string"?y.imageSizes:void 0,media:typeof y.media=="string"?y.media:void 0})}},Ie.preloadModule=function(R,y){if(typeof R=="string")if(y){var Z=K(y.as,y.crossOrigin);f.d.m(R,{as:typeof y.as=="string"&&y.as!=="script"?y.as:void 0,crossOrigin:Z,integrity:typeof y.integrity=="string"?y.integrity:void 0})}else f.d.m(R)},Ie.requestFormReset=function(R){f.d.r(R)},Ie.unstable_batchedUpdates=function(R,y){return R(y)},Ie.useFormState=function(R,y,Z){return M.H.useFormState(R,y,Z)},Ie.useFormStatus=function(){return M.H.useHostTransitionStatus()},Ie.version="19.0.0",Ie}var Ur;function ah(){if(Ur)return fc.exports;Ur=1;function i(){if(!(typeof __REACT_DEVTOOLS_GLOBAL_HOOK__>"u"||typeof __REACT_DEVTOOLS_GLOBAL_HOOK__.checkDCE!="function"))try{__REACT_DEVTOOLS_GLOBAL_HOOK__.checkDCE(i)}catch(v){console.error(v)}}return i(),fc.exports=th(),fc.exports}/**
 * @license React
 * react-dom-client.production.js
 *
 * Copyright (c) Meta Platforms, Inc. and affiliates.
 *
 * This source code is licensed under the MIT license found in the
 * LICENSE file in the root directory of this source tree.
 */var kr;function nh(){if(kr)return Zn;kr=1;var i=Id(),v=oc(),b=ah();function f(e){var t="https://react.dev/errors/"+e;if(1<arguments.length){t+="?args[]="+encodeURIComponent(arguments[1]);for(var a=2;a<arguments.length;a++)t+="&args[]="+encodeURIComponent(arguments[a])}return"Minified React error #"+e+"; visit "+t+" for the full message or use the non-minified dev environment for full errors and additional helpful warnings."}function z(e){return!(!e||e.nodeType!==1&&e.nodeType!==9&&e.nodeType!==11)}var X=Symbol.for("react.element"),M=Symbol.for("react.transitional.element"),K=Symbol.for("react.portal"),R=Symbol.for("react.fragment"),y=Symbol.for("react.strict_mode"),Z=Symbol.for("react.profiler"),J=Symbol.for("react.provider"),ae=Symbol.for("react.consumer"),ue=Symbol.for("react.context"),he=Symbol.for("react.forward_ref"),ce=Symbol.for("react.suspense"),me=Symbol.for("react.suspense_list"),Te=Symbol.for("react.memo"),fe=Symbol.for("react.lazy"),Me=Symbol.for("react.offscreen"),Ge=Symbol.for("react.memo_cache_sentinel"),q=Symbol.iterator;function Ne(e){return e===null||typeof e!="object"?null:(e=q&&e[q]||e["@@iterator"],typeof e=="function"?e:null)}var Le=Symbol.for("react.client.reference");function it(e){if(e==null)return null;if(typeof e=="function")return e.$$typeof===Le?null:e.displayName||e.name||null;if(typeof e=="string")return e;switch(e){case R:return"Fragment";case K:return"Portal";case Z:return"Profiler";case y:return"StrictMode";case ce:return"Suspense";case me:return"SuspenseList"}if(typeof e=="object")switch(e.$$typeof){case ue:return(e.displayName||"Context")+".Provider";case ae:return(e._context.displayName||"Context")+".Consumer";case he:var t=e.render;return e=e.displayName,e||(e=t.displayName||t.name||"",e=e!==""?"ForwardRef("+e+")":"ForwardRef"),e;case Te:return t=e.displayName||null,t!==null?t:it(e.type)||"Memo";case fe:t=e._payload,e=e._init;try{return it(e(t))}catch{}}return null}var H=v.__CLIENT_INTERNALS_DO_NOT_USE_OR_WARN_USERS_THEY_CANNOT_UPGRADE,P=Object.assign,Xe,de;function et(e){if(Xe===void 0)try{throw Error()}catch(a){var t=a.stack.trim().match(/\n( *(at )?)/);Xe=t&&t[1]||"",de=-1<a.stack.indexOf(`
    at`)?" (<anonymous>)":-1<a.stack.indexOf("@")?"@unknown:0:0":""}return`
`+Xe+e+de}var _e=!1;function De(e,t){if(!e||_e)return"";_e=!0;var a=Error.prepareStackTrace;Error.prepareStackTrace=void 0;try{var n={DetermineComponentFrameRoot:function(){try{if(t){var w=function(){throw Error()};if(Object.defineProperty(w.prototype,"props",{set:function(){throw Error()}}),typeof Reflect=="object"&&Reflect.construct){try{Reflect.construct(w,[])}catch(S){var _=S}Reflect.construct(e,[],w)}else{try{w.call()}catch(S){_=S}e.call(w.prototype)}}else{try{throw Error()}catch(S){_=S}(w=e())&&typeof w.catch=="function"&&w.catch(function(){})}}catch(S){if(S&&_&&typeof S.stack=="string")return[S.stack,_.stack]}return[null,null]}};n.DetermineComponentFrameRoot.displayName="DetermineComponentFrameRoot";var l=Object.getOwnPropertyDescriptor(n.DetermineComponentFrameRoot,"name");l&&l.configurable&&Object.defineProperty(n.DetermineComponentFrameRoot,"name",{value:"DetermineComponentFrameRoot"});var u=n.DetermineComponentFrameRoot(),c=u[0],r=u[1];if(c&&r){var o=c.split(`
`),m=r.split(`
`);for(l=n=0;n<o.length&&!o[n].includes("DetermineComponentFrameRoot");)n++;for(;l<m.length&&!m[l].includes("DetermineComponentFrameRoot");)l++;if(n===o.length||l===m.length)for(n=o.length-1,l=m.length-1;1<=n&&0<=l&&o[n]!==m[l];)l--;for(;1<=n&&0<=l;n--,l--)if(o[n]!==m[l]){if(n!==1||l!==1)do if(n--,l--,0>l||o[n]!==m[l]){var x=`
`+o[n].replace(" at new "," at ");return e.displayName&&x.includes("<anonymous>")&&(x=x.replace("<anonymous>",e.displayName)),x}while(1<=n&&0<=l);break}}}finally{_e=!1,Error.prepareStackTrace=a}return(a=e?e.displayName||e.name:"")?et(a):""}function O(e){switch(e.tag){case 26:case 27:case 5:return et(e.type);case 16:return et("Lazy");case 13:return et("Suspense");case 19:return et("SuspenseList");case 0:case 15:return e=De(e.type,!1),e;case 11:return e=De(e.type.render,!1),e;case 1:return e=De(e.type,!0),e;default:return""}}function Q(e){try{var t="";do t+=O(e),e=e.return;while(e);return t}catch(a){return`
Error generating stack: `+a.message+`
`+a.stack}}function A(e){var t=e,a=e;if(e.alternate)for(;t.return;)t=t.return;else{e=t;do t=e,(t.flags&4098)!==0&&(a=t.return),e=t.return;while(e)}return t.tag===3?a:null}function G(e){if(e.tag===13){var t=e.memoizedState;if(t===null&&(e=e.alternate,e!==null&&(t=e.memoizedState)),t!==null)return t.dehydrated}return null}function d(e){if(A(e)!==e)throw Error(f(188))}function N(e){var t=e.alternate;if(!t){if(t=A(e),t===null)throw Error(f(188));return t!==e?null:e}for(var a=e,n=t;;){var l=a.return;if(l===null)break;var u=l.alternate;if(u===null){if(n=l.return,n!==null){a=n;continue}break}if(l.child===u.child){for(u=l.child;u;){if(u===a)return d(l),e;if(u===n)return d(l),t;u=u.sibling}throw Error(f(188))}if(a.return!==n.return)a=l,n=u;else{for(var c=!1,r=l.child;r;){if(r===a){c=!0,a=l,n=u;break}if(r===n){c=!0,n=l,a=u;break}r=r.sibling}if(!c){for(r=u.child;r;){if(r===a){c=!0,a=u,n=l;break}if(r===n){c=!0,n=u,a=l;break}r=r.sibling}if(!c)throw Error(f(189))}}if(a.alternate!==n)throw Error(f(190))}if(a.tag!==3)throw Error(f(188));return a.stateNode.current===a?e:t}function B(e){var t=e.tag;if(t===5||t===26||t===27||t===6)return e;for(e=e.child;e!==null;){if(t=B(e),t!==null)return t;e=e.sibling}return null}var D=Array.isArray,j=b.__DOM_INTERNALS_DO_NOT_USE_OR_WARN_USERS_THEY_CANNOT_UPGRADE,ne={pending:!1,data:null,method:null,action:null},$=[],Qe=-1;function re(e){return{current:e}}function Ee(e){0>Qe||(e.current=$[Qe],$[Qe]=null,Qe--)}function ve(e,t){Qe++,$[Qe]=e.current,e.current=t}var $e=re(null),Qt=re(null),bt=re(null),ft=re(null);function fa(e,t){switch(ve(bt,t),ve(Qt,e),ve($e,null),e=t.nodeType,e){case 9:case 11:t=(t=t.documentElement)&&(t=t.namespaceURI)?Ad(t):0;break;default:if(e=e===8?t.parentNode:t,t=e.tagName,e=e.namespaceURI)e=Ad(e),t=wd(e,t);else switch(t){case"svg":t=1;break;case"math":t=2;break;default:t=0}}Ee($e),ve($e,t)}function Zt(){Ee($e),Ee(Qt),Ee(bt)}function cn(e){e.memoizedState!==null&&ve(ft,e);var t=$e.current,a=wd(t,e.type);t!==a&&(ve(Qt,e),ve($e,a))}function Ca(e){Qt.current===e&&(Ee($e),Ee(Qt)),ft.current===e&&(Ee(ft),Gl._currentValue=ne)}var Kn=Object.prototype.hasOwnProperty,Jn=i.unstable_scheduleCallback,rn=i.unstable_cancelCallback,yc=i.unstable_shouldYield,Sc=i.unstable_requestPaint,E=i.unstable_now,I=i.unstable_getCurrentPriorityLevel,Be=i.unstable_ImmediatePriority,tt=i.unstable_UserBlockingPriority,at=i.unstable_NormalPriority,$n=i.unstable_LowPriority,ms=i.unstable_IdlePriority,rm=i.log,sm=i.unstable_setDisableYieldValue,Wn=null,dt=null;function om(e){if(dt&&typeof dt.onCommitFiberRoot=="function")try{dt.onCommitFiberRoot(Wn,e,void 0,(e.current.flags&128)===128)}catch{}}function da(e){if(typeof rm=="function"&&sm(e),dt&&typeof dt.setStrictMode=="function")try{dt.setStrictMode(Wn,e)}catch{}}var ht=Math.clz32?Math.clz32:hm,fm=Math.log,dm=Math.LN2;function hm(e){return e>>>=0,e===0?32:31-(fm(e)/dm|0)|0}var $l=128,Wl=4194304;function Ha(e){var t=e&42;if(t!==0)return t;switch(e&-e){case 1:return 1;case 2:return 2;case 4:return 4;case 8:return 8;case 16:return 16;case 32:return 32;case 64:return 64;case 128:case 256:case 512:case 1024:case 2048:case 4096:case 8192:case 16384:case 32768:case 65536:case 131072:case 262144:case 524288:case 1048576:case 2097152:return e&4194176;case 4194304:case 8388608:case 16777216:case 33554432:return e&62914560;case 67108864:return 67108864;case 134217728:return 134217728;case 268435456:return 268435456;case 536870912:return 536870912;case 1073741824:return 0;default:return e}}function Fl(e,t){var a=e.pendingLanes;if(a===0)return 0;var n=0,l=e.suspendedLanes,u=e.pingedLanes,c=e.warmLanes;e=e.finishedLanes!==0;var r=a&134217727;return r!==0?(a=r&~l,a!==0?n=Ha(a):(u&=r,u!==0?n=Ha(u):e||(c=r&~c,c!==0&&(n=Ha(c))))):(r=a&~l,r!==0?n=Ha(r):u!==0?n=Ha(u):e||(c=a&~c,c!==0&&(n=Ha(c)))),n===0?0:t!==0&&t!==n&&(t&l)===0&&(l=n&-n,c=t&-t,l>=c||l===32&&(c&4194176)!==0)?t:n}function Fn(e,t){return(e.pendingLanes&~(e.suspendedLanes&~e.pingedLanes)&t)===0}function mm(e,t){switch(e){case 1:case 2:case 4:case 8:return t+250;case 16:case 32:case 64:case 128:case 256:case 512:case 1024:case 2048:case 4096:case 8192:case 16384:case 32768:case 65536:case 131072:case 262144:case 524288:case 1048576:case 2097152:return t+5e3;case 4194304:case 8388608:case 16777216:case 33554432:return-1;case 67108864:case 134217728:case 268435456:case 536870912:case 1073741824:return-1;default:return-1}}function vs(){var e=$l;return $l<<=1,($l&4194176)===0&&($l=128),e}function ps(){var e=Wl;return Wl<<=1,(Wl&62914560)===0&&(Wl=4194304),e}function xc(e){for(var t=[],a=0;31>a;a++)t.push(e);return t}function Pn(e,t){e.pendingLanes|=t,t!==268435456&&(e.suspendedLanes=0,e.pingedLanes=0,e.warmLanes=0)}function vm(e,t,a,n,l,u){var c=e.pendingLanes;e.pendingLanes=a,e.suspendedLanes=0,e.pingedLanes=0,e.warmLanes=0,e.expiredLanes&=a,e.entangledLanes&=a,e.errorRecoveryDisabledLanes&=a,e.shellSuspendCounter=0;var r=e.entanglements,o=e.expirationTimes,m=e.hiddenUpdates;for(a=c&~a;0<a;){var x=31-ht(a),w=1<<x;r[x]=0,o[x]=-1;var _=m[x];if(_!==null)for(m[x]=null,x=0;x<_.length;x++){var S=_[x];S!==null&&(S.lane&=-536870913)}a&=~w}n!==0&&gs(e,n,0),u!==0&&l===0&&e.tag!==0&&(e.suspendedLanes|=u&~(c&~t))}function gs(e,t,a){e.pendingLanes|=t,e.suspendedLanes&=~t;var n=31-ht(t);e.entangledLanes|=t,e.entanglements[n]=e.entanglements[n]|1073741824|a&4194218}function _s(e,t){var a=e.entangledLanes|=t;for(e=e.entanglements;a;){var n=31-ht(a),l=1<<n;l&t|e[n]&t&&(e[n]|=t),a&=~l}}function bs(e){return e&=-e,2<e?8<e?(e&134217727)!==0?32:268435456:8:2}function ys(){var e=j.p;return e!==0?e:(e=window.event,e===void 0?32:Qd(e.type))}function pm(e,t){var a=j.p;try{return j.p=e,t()}finally{j.p=a}}var ha=Math.random().toString(36).slice(2),nt="__reactFiber$"+ha,rt="__reactProps$"+ha,sn="__reactContainer$"+ha,Tc="__reactEvents$"+ha,gm="__reactListeners$"+ha,_m="__reactHandles$"+ha,Ss="__reactResources$"+ha,In="__reactMarker$"+ha;function Ec(e){delete e[nt],delete e[rt],delete e[Tc],delete e[gm],delete e[_m]}function Ba(e){var t=e[nt];if(t)return t;for(var a=e.parentNode;a;){if(t=a[sn]||a[nt]){if(a=t.alternate,t.child!==null||a!==null&&a.child!==null)for(e=Rd(e);e!==null;){if(a=e[nt])return a;e=Rd(e)}return t}e=a,a=e.parentNode}return null}function on(e){if(e=e[nt]||e[sn]){var t=e.tag;if(t===5||t===6||t===13||t===26||t===27||t===3)return e}return null}function el(e){var t=e.tag;if(t===5||t===26||t===27||t===6)return e.stateNode;throw Error(f(33))}function fn(e){var t=e[Ss];return t||(t=e[Ss]={hoistableStyles:new Map,hoistableScripts:new Map}),t}function Ze(e){e[In]=!0}var xs=new Set,Ts={};function qa(e,t){dn(e,t),dn(e+"Capture",t)}function dn(e,t){for(Ts[e]=t,e=0;e<t.length;e++)xs.add(t[e])}var Vt=!(typeof window>"u"||typeof window.document>"u"||typeof window.document.createElement>"u"),bm=RegExp("^[:A-Z_a-z\\u00C0-\\u00D6\\u00D8-\\u00F6\\u00F8-\\u02FF\\u0370-\\u037D\\u037F-\\u1FFF\\u200C-\\u200D\\u2070-\\u218F\\u2C00-\\u2FEF\\u3001-\\uD7FF\\uF900-\\uFDCF\\uFDF0-\\uFFFD][:A-Z_a-z\\u00C0-\\u00D6\\u00D8-\\u00F6\\u00F8-\\u02FF\\u0370-\\u037D\\u037F-\\u1FFF\\u200C-\\u200D\\u2070-\\u218F\\u2C00-\\u2FEF\\u3001-\\uD7FF\\uF900-\\uFDCF\\uFDF0-\\uFFFD\\-.0-9\\u00B7\\u0300-\\u036F\\u203F-\\u2040]*$"),Es={},As={};function ym(e){return Kn.call(As,e)?!0:Kn.call(Es,e)?!1:bm.test(e)?As[e]=!0:(Es[e]=!0,!1)}function Pl(e,t,a){if(ym(t))if(a===null)e.removeAttribute(t);else{switch(typeof a){case"undefined":case"function":case"symbol":e.removeAttribute(t);return;case"boolean":var n=t.toLowerCase().slice(0,5);if(n!=="data-"&&n!=="aria-"){e.removeAttribute(t);return}}e.setAttribute(t,""+a)}}function Il(e,t,a){if(a===null)e.removeAttribute(t);else{switch(typeof a){case"undefined":case"function":case"symbol":case"boolean":e.removeAttribute(t);return}e.setAttribute(t,""+a)}}function Kt(e,t,a,n){if(n===null)e.removeAttribute(a);else{switch(typeof n){case"undefined":case"function":case"symbol":case"boolean":e.removeAttribute(a);return}e.setAttributeNS(t,a,""+n)}}function yt(e){switch(typeof e){case"bigint":case"boolean":case"number":case"string":case"undefined":return e;case"object":return e;default:return""}}function ws(e){var t=e.type;return(e=e.nodeName)&&e.toLowerCase()==="input"&&(t==="checkbox"||t==="radio")}function Sm(e){var t=ws(e)?"checked":"value",a=Object.getOwnPropertyDescriptor(e.constructor.prototype,t),n=""+e[t];if(!e.hasOwnProperty(t)&&typeof a<"u"&&typeof a.get=="function"&&typeof a.set=="function"){var l=a.get,u=a.set;return Object.defineProperty(e,t,{configurable:!0,get:function(){return l.call(this)},set:function(c){n=""+c,u.call(this,c)}}),Object.defineProperty(e,t,{enumerable:a.enumerable}),{getValue:function(){return n},setValue:function(c){n=""+c},stopTracking:function(){e._valueTracker=null,delete e[t]}}}}function eu(e){e._valueTracker||(e._valueTracker=Sm(e))}function Ns(e){if(!e)return!1;var t=e._valueTracker;if(!t)return!0;var a=t.getValue(),n="";return e&&(n=ws(e)?e.checked?"true":"false":e.value),e=n,e!==a?(t.setValue(e),!0):!1}function tu(e){if(e=e||(typeof document<"u"?document:void 0),typeof e>"u")return null;try{return e.activeElement||e.body}catch{return e.body}}var xm=/[\n"\\]/g;function St(e){return e.replace(xm,function(t){return"\\"+t.charCodeAt(0).toString(16)+" "})}function Ac(e,t,a,n,l,u,c,r){e.name="",c!=null&&typeof c!="function"&&typeof c!="symbol"&&typeof c!="boolean"?e.type=c:e.removeAttribute("type"),t!=null?c==="number"?(t===0&&e.value===""||e.value!=t)&&(e.value=""+yt(t)):e.value!==""+yt(t)&&(e.value=""+yt(t)):c!=="submit"&&c!=="reset"||e.removeAttribute("value"),t!=null?wc(e,c,yt(t)):a!=null?wc(e,c,yt(a)):n!=null&&e.removeAttribute("value"),l==null&&u!=null&&(e.defaultChecked=!!u),l!=null&&(e.checked=l&&typeof l!="function"&&typeof l!="symbol"),r!=null&&typeof r!="function"&&typeof r!="symbol"&&typeof r!="boolean"?e.name=""+yt(r):e.removeAttribute("name")}function zs(e,t,a,n,l,u,c,r){if(u!=null&&typeof u!="function"&&typeof u!="symbol"&&typeof u!="boolean"&&(e.type=u),t!=null||a!=null){if(!(u!=="submit"&&u!=="reset"||t!=null))return;a=a!=null?""+yt(a):"",t=t!=null?""+yt(t):a,r||t===e.value||(e.value=t),e.defaultValue=t}n=n??l,n=typeof n!="function"&&typeof n!="symbol"&&!!n,e.checked=r?e.checked:!!n,e.defaultChecked=!!n,c!=null&&typeof c!="function"&&typeof c!="symbol"&&typeof c!="boolean"&&(e.name=c)}function wc(e,t,a){t==="number"&&tu(e.ownerDocument)===e||e.defaultValue===""+a||(e.defaultValue=""+a)}function hn(e,t,a,n){if(e=e.options,t){t={};for(var l=0;l<a.length;l++)t["$"+a[l]]=!0;for(a=0;a<e.length;a++)l=t.hasOwnProperty("$"+e[a].value),e[a].selected!==l&&(e[a].selected=l),l&&n&&(e[a].defaultSelected=!0)}else{for(a=""+yt(a),t=null,l=0;l<e.length;l++){if(e[l].value===a){e[l].selected=!0,n&&(e[l].defaultSelected=!0);return}t!==null||e[l].disabled||(t=e[l])}t!==null&&(t.selected=!0)}}function Rs(e,t,a){if(t!=null&&(t=""+yt(t),t!==e.value&&(e.value=t),a==null)){e.defaultValue!==t&&(e.defaultValue=t);return}e.defaultValue=a!=null?""+yt(a):""}function Os(e,t,a,n){if(t==null){if(n!=null){if(a!=null)throw Error(f(92));if(D(n)){if(1<n.length)throw Error(f(93));n=n[0]}a=n}a==null&&(a=""),t=a}a=yt(t),e.defaultValue=a,n=e.textContent,n===a&&n!==""&&n!==null&&(e.value=n)}function mn(e,t){if(t){var a=e.firstChild;if(a&&a===e.lastChild&&a.nodeType===3){a.nodeValue=t;return}}e.textContent=t}var Tm=new Set("animationIterationCount aspectRatio borderImageOutset borderImageSlice borderImageWidth boxFlex boxFlexGroup boxOrdinalGroup columnCount columns flex flexGrow flexPositive flexShrink flexNegative flexOrder gridArea gridRow gridRowEnd gridRowSpan gridRowStart gridColumn gridColumnEnd gridColumnSpan gridColumnStart fontWeight lineClamp lineHeight opacity order orphans scale tabSize widows zIndex zoom fillOpacity floodOpacity stopOpacity strokeDasharray strokeDashoffset strokeMiterlimit strokeOpacity strokeWidth MozAnimationIterationCount MozBoxFlex MozBoxFlexGroup MozLineClamp msAnimationIterationCount msFlex msZoom msFlexGrow msFlexNegative msFlexOrder msFlexPositive msFlexShrink msGridColumn msGridColumnSpan msGridRow msGridRowSpan WebkitAnimationIterationCount WebkitBoxFlex WebKitBoxFlexGroup WebkitBoxOrdinalGroup WebkitColumnCount WebkitColumns WebkitFlex WebkitFlexGrow WebkitFlexPositive WebkitFlexShrink WebkitLineClamp".split(" "));function Ms(e,t,a){var n=t.indexOf("--")===0;a==null||typeof a=="boolean"||a===""?n?e.setProperty(t,""):t==="float"?e.cssFloat="":e[t]="":n?e.setProperty(t,a):typeof a!="number"||a===0||Tm.has(t)?t==="float"?e.cssFloat=a:e[t]=(""+a).trim():e[t]=a+"px"}function js(e,t,a){if(t!=null&&typeof t!="object")throw Error(f(62));if(e=e.style,a!=null){for(var n in a)!a.hasOwnProperty(n)||t!=null&&t.hasOwnProperty(n)||(n.indexOf("--")===0?e.setProperty(n,""):n==="float"?e.cssFloat="":e[n]="");for(var l in t)n=t[l],t.hasOwnProperty(l)&&a[l]!==n&&Ms(e,l,n)}else for(var u in t)t.hasOwnProperty(u)&&Ms(e,u,t[u])}function Nc(e){if(e.indexOf("-")===-1)return!1;switch(e){case"annotation-xml":case"color-profile":case"font-face":case"font-face-src":case"font-face-uri":case"font-face-format":case"font-face-name":case"missing-glyph":return!1;default:return!0}}var Em=new Map([["acceptCharset","accept-charset"],["htmlFor","for"],["httpEquiv","http-equiv"],["crossOrigin","crossorigin"],["accentHeight","accent-height"],["alignmentBaseline","alignment-baseline"],["arabicForm","arabic-form"],["baselineShift","baseline-shift"],["capHeight","cap-height"],["clipPath","clip-path"],["clipRule","clip-rule"],["colorInterpolation","color-interpolation"],["colorInterpolationFilters","color-interpolation-filters"],["colorProfile","color-profile"],["colorRendering","color-rendering"],["dominantBaseline","dominant-baseline"],["enableBackground","enable-background"],["fillOpacity","fill-opacity"],["fillRule","fill-rule"],["floodColor","flood-color"],["floodOpacity","flood-opacity"],["fontFamily","font-family"],["fontSize","font-size"],["fontSizeAdjust","font-size-adjust"],["fontStretch","font-stretch"],["fontStyle","font-style"],["fontVariant","font-variant"],["fontWeight","font-weight"],["glyphName","glyph-name"],["glyphOrientationHorizontal","glyph-orientation-horizontal"],["glyphOrientationVertical","glyph-orientation-vertical"],["horizAdvX","horiz-adv-x"],["horizOriginX","horiz-origin-x"],["imageRendering","image-rendering"],["letterSpacing","letter-spacing"],["lightingColor","lighting-color"],["markerEnd","marker-end"],["markerMid","marker-mid"],["markerStart","marker-start"],["overlinePosition","overline-position"],["overlineThickness","overline-thickness"],["paintOrder","paint-order"],["panose-1","panose-1"],["pointerEvents","pointer-events"],["renderingIntent","rendering-intent"],["shapeRendering","shape-rendering"],["stopColor","stop-color"],["stopOpacity","stop-opacity"],["strikethroughPosition","strikethrough-position"],["strikethroughThickness","strikethrough-thickness"],["strokeDasharray","stroke-dasharray"],["strokeDashoffset","stroke-dashoffset"],["strokeLinecap","stroke-linecap"],["strokeLinejoin","stroke-linejoin"],["strokeMiterlimit","stroke-miterlimit"],["strokeOpacity","stroke-opacity"],["strokeWidth","stroke-width"],["textAnchor","text-anchor"],["textDecoration","text-decoration"],["textRendering","text-rendering"],["transformOrigin","transform-origin"],["underlinePosition","underline-position"],["underlineThickness","underline-thickness"],["unicodeBidi","unicode-bidi"],["unicodeRange","unicode-range"],["unitsPerEm","units-per-em"],["vAlphabetic","v-alphabetic"],["vHanging","v-hanging"],["vIdeographic","v-ideographic"],["vMathematical","v-mathematical"],["vectorEffect","vector-effect"],["vertAdvY","vert-adv-y"],["vertOriginX","vert-origin-x"],["vertOriginY","vert-origin-y"],["wordSpacing","word-spacing"],["writingMode","writing-mode"],["xmlnsXlink","xmlns:xlink"],["xHeight","x-height"]]),Am=/^[\u0000-\u001F ]*j[\r\n\t]*a[\r\n\t]*v[\r\n\t]*a[\r\n\t]*s[\r\n\t]*c[\r\n\t]*r[\r\n\t]*i[\r\n\t]*p[\r\n\t]*t[\r\n\t]*:/i;function au(e){return Am.test(""+e)?"javascript:throw new Error('React has blocked a javascript: URL as a security precaution.')":e}var zc=null;function Rc(e){return e=e.target||e.srcElement||window,e.correspondingUseElement&&(e=e.correspondingUseElement),e.nodeType===3?e.parentNode:e}var vn=null,pn=null;function Ds(e){var t=on(e);if(t&&(e=t.stateNode)){var a=e[rt]||null;e:switch(e=t.stateNode,t.type){case"input":if(Ac(e,a.value,a.defaultValue,a.defaultValue,a.checked,a.defaultChecked,a.type,a.name),t=a.name,a.type==="radio"&&t!=null){for(a=e;a.parentNode;)a=a.parentNode;for(a=a.querySelectorAll('input[name="'+St(""+t)+'"][type="radio"]'),t=0;t<a.length;t++){var n=a[t];if(n!==e&&n.form===e.form){var l=n[rt]||null;if(!l)throw Error(f(90));Ac(n,l.value,l.defaultValue,l.defaultValue,l.checked,l.defaultChecked,l.type,l.name)}}for(t=0;t<a.length;t++)n=a[t],n.form===e.form&&Ns(n)}break e;case"textarea":Rs(e,a.value,a.defaultValue);break e;case"select":t=a.value,t!=null&&hn(e,!!a.multiple,t,!1)}}}var Oc=!1;function Us(e,t,a){if(Oc)return e(t,a);Oc=!0;try{var n=e(t);return n}finally{if(Oc=!1,(vn!==null||pn!==null)&&(qu(),vn&&(t=vn,e=pn,pn=vn=null,Ds(t),e)))for(t=0;t<e.length;t++)Ds(e[t])}}function tl(e,t){var a=e.stateNode;if(a===null)return null;var n=a[rt]||null;if(n===null)return null;a=n[t];e:switch(t){case"onClick":case"onClickCapture":case"onDoubleClick":case"onDoubleClickCapture":case"onMouseDown":case"onMouseDownCapture":case"onMouseMove":case"onMouseMoveCapture":case"onMouseUp":case"onMouseUpCapture":case"onMouseEnter":(n=!n.disabled)||(e=e.type,n=!(e==="button"||e==="input"||e==="select"||e==="textarea")),e=!n;break e;default:e=!1}if(e)return null;if(a&&typeof a!="function")throw Error(f(231,t,typeof a));return a}var Mc=!1;if(Vt)try{var al={};Object.defineProperty(al,"passive",{get:function(){Mc=!0}}),window.addEventListener("test",al,al),window.removeEventListener("test",al,al)}catch{Mc=!1}var ma=null,jc=null,nu=null;function ks(){if(nu)return nu;var e,t=jc,a=t.length,n,l="value"in ma?ma.value:ma.textContent,u=l.length;for(e=0;e<a&&t[e]===l[e];e++);var c=a-e;for(n=1;n<=c&&t[a-n]===l[u-n];n++);return nu=l.slice(e,1<n?1-n:void 0)}function lu(e){var t=e.keyCode;return"charCode"in e?(e=e.charCode,e===0&&t===13&&(e=13)):e=t,e===10&&(e=13),32<=e||e===13?e:0}function uu(){return!0}function Cs(){return!1}function st(e){function t(a,n,l,u,c){this._reactName=a,this._targetInst=l,this.type=n,this.nativeEvent=u,this.target=c,this.currentTarget=null;for(var r in e)e.hasOwnProperty(r)&&(a=e[r],this[r]=a?a(u):u[r]);return this.isDefaultPrevented=(u.defaultPrevented!=null?u.defaultPrevented:u.returnValue===!1)?uu:Cs,this.isPropagationStopped=Cs,this}return P(t.prototype,{preventDefault:function(){this.defaultPrevented=!0;var a=this.nativeEvent;a&&(a.preventDefault?a.preventDefault():typeof a.returnValue!="unknown"&&(a.returnValue=!1),this.isDefaultPrevented=uu)},stopPropagation:function(){var a=this.nativeEvent;a&&(a.stopPropagation?a.stopPropagation():typeof a.cancelBubble!="unknown"&&(a.cancelBubble=!0),this.isPropagationStopped=uu)},persist:function(){},isPersistent:uu}),t}var Ya={eventPhase:0,bubbles:0,cancelable:0,timeStamp:function(e){return e.timeStamp||Date.now()},defaultPrevented:0,isTrusted:0},cu=st(Ya),nl=P({},Ya,{view:0,detail:0}),wm=st(nl),Dc,Uc,ll,iu=P({},nl,{screenX:0,screenY:0,clientX:0,clientY:0,pageX:0,pageY:0,ctrlKey:0,shiftKey:0,altKey:0,metaKey:0,getModifierState:Cc,button:0,buttons:0,relatedTarget:function(e){return e.relatedTarget===void 0?e.fromElement===e.srcElement?e.toElement:e.fromElement:e.relatedTarget},movementX:function(e){return"movementX"in e?e.movementX:(e!==ll&&(ll&&e.type==="mousemove"?(Dc=e.screenX-ll.screenX,Uc=e.screenY-ll.screenY):Uc=Dc=0,ll=e),Dc)},movementY:function(e){return"movementY"in e?e.movementY:Uc}}),Hs=st(iu),Nm=P({},iu,{dataTransfer:0}),zm=st(Nm),Rm=P({},nl,{relatedTarget:0}),kc=st(Rm),Om=P({},Ya,{animationName:0,elapsedTime:0,pseudoElement:0}),Mm=st(Om),jm=P({},Ya,{clipboardData:function(e){return"clipboardData"in e?e.clipboardData:window.clipboardData}}),Dm=st(jm),Um=P({},Ya,{data:0}),Bs=st(Um),km={Esc:"Escape",Spacebar:" ",Left:"ArrowLeft",Up:"ArrowUp",Right:"ArrowRight",Down:"ArrowDown",Del:"Delete",Win:"OS",Menu:"ContextMenu",Apps:"ContextMenu",Scroll:"ScrollLock",MozPrintableKey:"Unidentified"},Cm={8:"Backspace",9:"Tab",12:"Clear",13:"Enter",16:"Shift",17:"Control",18:"Alt",19:"Pause",20:"CapsLock",27:"Escape",32:" ",33:"PageUp",34:"PageDown",35:"End",36:"Home",37:"ArrowLeft",38:"ArrowUp",39:"ArrowRight",40:"ArrowDown",45:"Insert",46:"Delete",112:"F1",113:"F2",114:"F3",115:"F4",116:"F5",117:"F6",118:"F7",119:"F8",120:"F9",121:"F10",122:"F11",123:"F12",144:"NumLock",145:"ScrollLock",224:"Meta"},Hm={Alt:"altKey",Control:"ctrlKey",Meta:"metaKey",Shift:"shiftKey"};function Bm(e){var t=this.nativeEvent;return t.getModifierState?t.getModifierState(e):(e=Hm[e])?!!t[e]:!1}function Cc(){return Bm}var qm=P({},nl,{key:function(e){if(e.key){var t=km[e.key]||e.key;if(t!=="Unidentified")return t}return e.type==="keypress"?(e=lu(e),e===13?"Enter":String.fromCharCode(e)):e.type==="keydown"||e.type==="keyup"?Cm[e.keyCode]||"Unidentified":""},code:0,location:0,ctrlKey:0,shiftKey:0,altKey:0,metaKey:0,repeat:0,locale:0,getModifierState:Cc,charCode:function(e){return e.type==="keypress"?lu(e):0},keyCode:function(e){return e.type==="keydown"||e.type==="keyup"?e.keyCode:0},which:function(e){return e.type==="keypress"?lu(e):e.type==="keydown"||e.type==="keyup"?e.keyCode:0}}),Ym=st(qm),Gm=P({},iu,{pointerId:0,width:0,height:0,pressure:0,tangentialPressure:0,tiltX:0,tiltY:0,twist:0,pointerType:0,isPrimary:0}),qs=st(Gm),Lm=P({},nl,{touches:0,targetTouches:0,changedTouches:0,altKey:0,metaKey:0,ctrlKey:0,shiftKey:0,getModifierState:Cc}),Xm=st(Lm),Qm=P({},Ya,{propertyName:0,elapsedTime:0,pseudoElement:0}),Zm=st(Qm),Vm=P({},iu,{deltaX:function(e){return"deltaX"in e?e.deltaX:"wheelDeltaX"in e?-e.wheelDeltaX:0},deltaY:function(e){return"deltaY"in e?e.deltaY:"wheelDeltaY"in e?-e.wheelDeltaY:"wheelDelta"in e?-e.wheelDelta:0},deltaZ:0,deltaMode:0}),Km=st(Vm),Jm=P({},Ya,{newState:0,oldState:0}),$m=st(Jm),Wm=[9,13,27,32],Hc=Vt&&"CompositionEvent"in window,ul=null;Vt&&"documentMode"in document&&(ul=document.documentMode);var Fm=Vt&&"TextEvent"in window&&!ul,Ys=Vt&&(!Hc||ul&&8<ul&&11>=ul),Gs=" ",Ls=!1;function Xs(e,t){switch(e){case"keyup":return Wm.indexOf(t.keyCode)!==-1;case"keydown":return t.keyCode!==229;case"keypress":case"mousedown":case"focusout":return!0;default:return!1}}function Qs(e){return e=e.detail,typeof e=="object"&&"data"in e?e.data:null}var gn=!1;function Pm(e,t){switch(e){case"compositionend":return Qs(t);case"keypress":return t.which!==32?null:(Ls=!0,Gs);case"textInput":return e=t.data,e===Gs&&Ls?null:e;default:return null}}function Im(e,t){if(gn)return e==="compositionend"||!Hc&&Xs(e,t)?(e=ks(),nu=jc=ma=null,gn=!1,e):null;switch(e){case"paste":return null;case"keypress":if(!(t.ctrlKey||t.altKey||t.metaKey)||t.ctrlKey&&t.altKey){if(t.char&&1<t.char.length)return t.char;if(t.which)return String.fromCharCode(t.which)}return null;case"compositionend":return Ys&&t.locale!=="ko"?null:t.data;default:return null}}var ev={color:!0,date:!0,datetime:!0,"datetime-local":!0,email:!0,month:!0,number:!0,password:!0,range:!0,search:!0,tel:!0,text:!0,time:!0,url:!0,week:!0};function Zs(e){var t=e&&e.nodeName&&e.nodeName.toLowerCase();return t==="input"?!!ev[e.type]:t==="textarea"}function Vs(e,t,a,n){vn?pn?pn.push(n):pn=[n]:vn=n,t=Qu(t,"onChange"),0<t.length&&(a=new cu("onChange","change",null,a,n),e.push({event:a,listeners:t}))}var cl=null,il=null;function tv(e){yd(e,0)}function ru(e){var t=el(e);if(Ns(t))return e}function Ks(e,t){if(e==="change")return t}var Js=!1;if(Vt){var Bc;if(Vt){var qc="oninput"in document;if(!qc){var $s=document.createElement("div");$s.setAttribute("oninput","return;"),qc=typeof $s.oninput=="function"}Bc=qc}else Bc=!1;Js=Bc&&(!document.documentMode||9<document.documentMode)}function Ws(){cl&&(cl.detachEvent("onpropertychange",Fs),il=cl=null)}function Fs(e){if(e.propertyName==="value"&&ru(il)){var t=[];Vs(t,il,e,Rc(e)),Us(tv,t)}}function av(e,t,a){e==="focusin"?(Ws(),cl=t,il=a,cl.attachEvent("onpropertychange",Fs)):e==="focusout"&&Ws()}function nv(e){if(e==="selectionchange"||e==="keyup"||e==="keydown")return ru(il)}function lv(e,t){if(e==="click")return ru(t)}function uv(e,t){if(e==="input"||e==="change")return ru(t)}function cv(e,t){return e===t&&(e!==0||1/e===1/t)||e!==e&&t!==t}var mt=typeof Object.is=="function"?Object.is:cv;function rl(e,t){if(mt(e,t))return!0;if(typeof e!="object"||e===null||typeof t!="object"||t===null)return!1;var a=Object.keys(e),n=Object.keys(t);if(a.length!==n.length)return!1;for(n=0;n<a.length;n++){var l=a[n];if(!Kn.call(t,l)||!mt(e[l],t[l]))return!1}return!0}function Ps(e){for(;e&&e.firstChild;)e=e.firstChild;return e}function Is(e,t){var a=Ps(e);e=0;for(var n;a;){if(a.nodeType===3){if(n=e+a.textContent.length,e<=t&&n>=t)return{node:a,offset:t-e};e=n}e:{for(;a;){if(a.nextSibling){a=a.nextSibling;break e}a=a.parentNode}a=void 0}a=Ps(a)}}function eo(e,t){return e&&t?e===t?!0:e&&e.nodeType===3?!1:t&&t.nodeType===3?eo(e,t.parentNode):"contains"in e?e.contains(t):e.compareDocumentPosition?!!(e.compareDocumentPosition(t)&16):!1:!1}function to(e){e=e!=null&&e.ownerDocument!=null&&e.ownerDocument.defaultView!=null?e.ownerDocument.defaultView:window;for(var t=tu(e.document);t instanceof e.HTMLIFrameElement;){try{var a=typeof t.contentWindow.location.href=="string"}catch{a=!1}if(a)e=t.contentWindow;else break;t=tu(e.document)}return t}function Yc(e){var t=e&&e.nodeName&&e.nodeName.toLowerCase();return t&&(t==="input"&&(e.type==="text"||e.type==="search"||e.type==="tel"||e.type==="url"||e.type==="password")||t==="textarea"||e.contentEditable==="true")}function iv(e,t){var a=to(t);t=e.focusedElem;var n=e.selectionRange;if(a!==t&&t&&t.ownerDocument&&eo(t.ownerDocument.documentElement,t)){if(n!==null&&Yc(t)){if(e=n.start,a=n.end,a===void 0&&(a=e),"selectionStart"in t)t.selectionStart=e,t.selectionEnd=Math.min(a,t.value.length);else if(a=(e=t.ownerDocument||document)&&e.defaultView||window,a.getSelection){a=a.getSelection();var l=t.textContent.length,u=Math.min(n.start,l);n=n.end===void 0?u:Math.min(n.end,l),!a.extend&&u>n&&(l=n,n=u,u=l),l=Is(t,u);var c=Is(t,n);l&&c&&(a.rangeCount!==1||a.anchorNode!==l.node||a.anchorOffset!==l.offset||a.focusNode!==c.node||a.focusOffset!==c.offset)&&(e=e.createRange(),e.setStart(l.node,l.offset),a.removeAllRanges(),u>n?(a.addRange(e),a.extend(c.node,c.offset)):(e.setEnd(c.node,c.offset),a.addRange(e)))}}for(e=[],a=t;a=a.parentNode;)a.nodeType===1&&e.push({element:a,left:a.scrollLeft,top:a.scrollTop});for(typeof t.focus=="function"&&t.focus(),t=0;t<e.length;t++)a=e[t],a.element.scrollLeft=a.left,a.element.scrollTop=a.top}}var rv=Vt&&"documentMode"in document&&11>=document.documentMode,_n=null,Gc=null,sl=null,Lc=!1;function ao(e,t,a){var n=a.window===a?a.document:a.nodeType===9?a:a.ownerDocument;Lc||_n==null||_n!==tu(n)||(n=_n,"selectionStart"in n&&Yc(n)?n={start:n.selectionStart,end:n.selectionEnd}:(n=(n.ownerDocument&&n.ownerDocument.defaultView||window).getSelection(),n={anchorNode:n.anchorNode,anchorOffset:n.anchorOffset,focusNode:n.focusNode,focusOffset:n.focusOffset}),sl&&rl(sl,n)||(sl=n,n=Qu(Gc,"onSelect"),0<n.length&&(t=new cu("onSelect","select",null,t,a),e.push({event:t,listeners:n}),t.target=_n)))}function Ga(e,t){var a={};return a[e.toLowerCase()]=t.toLowerCase(),a["Webkit"+e]="webkit"+t,a["Moz"+e]="moz"+t,a}var bn={animationend:Ga("Animation","AnimationEnd"),animationiteration:Ga("Animation","AnimationIteration"),animationstart:Ga("Animation","AnimationStart"),transitionrun:Ga("Transition","TransitionRun"),transitionstart:Ga("Transition","TransitionStart"),transitioncancel:Ga("Transition","TransitionCancel"),transitionend:Ga("Transition","TransitionEnd")},Xc={},no={};Vt&&(no=document.createElement("div").style,"AnimationEvent"in window||(delete bn.animationend.animation,delete bn.animationiteration.animation,delete bn.animationstart.animation),"TransitionEvent"in window||delete bn.transitionend.transition);function La(e){if(Xc[e])return Xc[e];if(!bn[e])return e;var t=bn[e],a;for(a in t)if(t.hasOwnProperty(a)&&a in no)return Xc[e]=t[a];return e}var lo=La("animationend"),uo=La("animationiteration"),co=La("animationstart"),sv=La("transitionrun"),ov=La("transitionstart"),fv=La("transitioncancel"),io=La("transitionend"),ro=new Map,so="abort auxClick beforeToggle cancel canPlay canPlayThrough click close contextMenu copy cut drag dragEnd dragEnter dragExit dragLeave dragOver dragStart drop durationChange emptied encrypted ended error gotPointerCapture input invalid keyDown keyPress keyUp load loadedData loadedMetadata loadStart lostPointerCapture mouseDown mouseMove mouseOut mouseOver mouseUp paste pause play playing pointerCancel pointerDown pointerMove pointerOut pointerOver pointerUp progress rateChange reset resize seeked seeking stalled submit suspend timeUpdate touchCancel touchEnd touchStart volumeChange scroll scrollEnd toggle touchMove waiting wheel".split(" ");function jt(e,t){ro.set(e,t),qa(t,[e])}var xt=[],yn=0,Qc=0;function su(){for(var e=yn,t=Qc=yn=0;t<e;){var a=xt[t];xt[t++]=null;var n=xt[t];xt[t++]=null;var l=xt[t];xt[t++]=null;var u=xt[t];if(xt[t++]=null,n!==null&&l!==null){var c=n.pending;c===null?l.next=l:(l.next=c.next,c.next=l),n.pending=l}u!==0&&oo(a,l,u)}}function ou(e,t,a,n){xt[yn++]=e,xt[yn++]=t,xt[yn++]=a,xt[yn++]=n,Qc|=n,e.lanes|=n,e=e.alternate,e!==null&&(e.lanes|=n)}function Zc(e,t,a,n){return ou(e,t,a,n),fu(e)}function va(e,t){return ou(e,null,null,t),fu(e)}function oo(e,t,a){e.lanes|=a;var n=e.alternate;n!==null&&(n.lanes|=a);for(var l=!1,u=e.return;u!==null;)u.childLanes|=a,n=u.alternate,n!==null&&(n.childLanes|=a),u.tag===22&&(e=u.stateNode,e===null||e._visibility&1||(l=!0)),e=u,u=u.return;l&&t!==null&&e.tag===3&&(u=e.stateNode,l=31-ht(a),u=u.hiddenUpdates,e=u[l],e===null?u[l]=[t]:e.push(t),t.lane=a|536870912)}function fu(e){if(50<Ul)throw Ul=0,Fi=null,Error(f(185));for(var t=e.return;t!==null;)e=t,t=e.return;return e.tag===3?e.stateNode:null}var Sn={},fo=new WeakMap;function Tt(e,t){if(typeof e=="object"&&e!==null){var a=fo.get(e);return a!==void 0?a:(t={value:e,source:t,stack:Q(t)},fo.set(e,t),t)}return{value:e,source:t,stack:Q(t)}}var xn=[],Tn=0,du=null,hu=0,Et=[],At=0,Xa=null,Jt=1,$t="";function Qa(e,t){xn[Tn++]=hu,xn[Tn++]=du,du=e,hu=t}function ho(e,t,a){Et[At++]=Jt,Et[At++]=$t,Et[At++]=Xa,Xa=e;var n=Jt;e=$t;var l=32-ht(n)-1;n&=~(1<<l),a+=1;var u=32-ht(t)+l;if(30<u){var c=l-l%5;u=(n&(1<<c)-1).toString(32),n>>=c,l-=c,Jt=1<<32-ht(t)+l|a<<l|n,$t=u+e}else Jt=1<<u|a<<l|n,$t=e}function Vc(e){e.return!==null&&(Qa(e,1),ho(e,1,0))}function Kc(e){for(;e===du;)du=xn[--Tn],xn[Tn]=null,hu=xn[--Tn],xn[Tn]=null;for(;e===Xa;)Xa=Et[--At],Et[At]=null,$t=Et[--At],Et[At]=null,Jt=Et[--At],Et[At]=null}var ut=null,We=null,se=!1,Dt=null,Ht=!1,Jc=Error(f(519));function Za(e){var t=Error(f(418,""));throw dl(Tt(t,e)),Jc}function mo(e){var t=e.stateNode,a=e.type,n=e.memoizedProps;switch(t[nt]=e,t[rt]=n,a){case"dialog":le("cancel",t),le("close",t);break;case"iframe":case"object":case"embed":le("load",t);break;case"video":case"audio":for(a=0;a<Cl.length;a++)le(Cl[a],t);break;case"source":le("error",t);break;case"img":case"image":case"link":le("error",t),le("load",t);break;case"details":le("toggle",t);break;case"input":le("invalid",t),zs(t,n.value,n.defaultValue,n.checked,n.defaultChecked,n.type,n.name,!0),eu(t);break;case"select":le("invalid",t);break;case"textarea":le("invalid",t),Os(t,n.value,n.defaultValue,n.children),eu(t)}a=n.children,typeof a!="string"&&typeof a!="number"&&typeof a!="bigint"||t.textContent===""+a||n.suppressHydrationWarning===!0||Ed(t.textContent,a)?(n.popover!=null&&(le("beforetoggle",t),le("toggle",t)),n.onScroll!=null&&le("scroll",t),n.onScrollEnd!=null&&le("scrollend",t),n.onClick!=null&&(t.onclick=Zu),t=!0):t=!1,t||Za(e)}function vo(e){for(ut=e.return;ut;)switch(ut.tag){case 3:case 27:Ht=!0;return;case 5:case 13:Ht=!1;return;default:ut=ut.return}}function ol(e){if(e!==ut)return!1;if(!se)return vo(e),se=!0,!1;var t=!1,a;if((a=e.tag!==3&&e.tag!==27)&&((a=e.tag===5)&&(a=e.type,a=!(a!=="form"&&a!=="button")||mr(e.type,e.memoizedProps)),a=!a),a&&(t=!0),t&&We&&Za(e),vo(e),e.tag===13){if(e=e.memoizedState,e=e!==null?e.dehydrated:null,!e)throw Error(f(317));e:{for(e=e.nextSibling,t=0;e;){if(e.nodeType===8)if(a=e.data,a==="/$"){if(t===0){We=kt(e.nextSibling);break e}t--}else a!=="$"&&a!=="$!"&&a!=="$?"||t++;e=e.nextSibling}We=null}}else We=ut?kt(e.stateNode.nextSibling):null;return!0}function fl(){We=ut=null,se=!1}function dl(e){Dt===null?Dt=[e]:Dt.push(e)}var hl=Error(f(460)),po=Error(f(474)),$c={then:function(){}};function go(e){return e=e.status,e==="fulfilled"||e==="rejected"}function mu(){}function _o(e,t,a){switch(a=e[a],a===void 0?e.push(t):a!==t&&(t.then(mu,mu),t=a),t.status){case"fulfilled":return t.value;case"rejected":throw e=t.reason,e===hl?Error(f(483)):e;default:if(typeof t.status=="string")t.then(mu,mu);else{if(e=ye,e!==null&&100<e.shellSuspendCounter)throw Error(f(482));e=t,e.status="pending",e.then(function(n){if(t.status==="pending"){var l=t;l.status="fulfilled",l.value=n}},function(n){if(t.status==="pending"){var l=t;l.status="rejected",l.reason=n}})}switch(t.status){case"fulfilled":return t.value;case"rejected":throw e=t.reason,e===hl?Error(f(483)):e}throw ml=t,hl}}var ml=null;function bo(){if(ml===null)throw Error(f(459));var e=ml;return ml=null,e}var En=null,vl=0;function vu(e){var t=vl;return vl+=1,En===null&&(En=[]),_o(En,e,t)}function pl(e,t){t=t.props.ref,e.ref=t!==void 0?t:null}function pu(e,t){throw t.$$typeof===X?Error(f(525)):(e=Object.prototype.toString.call(t),Error(f(31,e==="[object Object]"?"object with keys {"+Object.keys(t).join(", ")+"}":e)))}function yo(e){var t=e._init;return t(e._payload)}function So(e){function t(p,h){if(e){var g=p.deletions;g===null?(p.deletions=[h],p.flags|=16):g.push(h)}}function a(p,h){if(!e)return null;for(;h!==null;)t(p,h),h=h.sibling;return null}function n(p){for(var h=new Map;p!==null;)p.key!==null?h.set(p.key,p):h.set(p.index,p),p=p.sibling;return h}function l(p,h){return p=Na(p,h),p.index=0,p.sibling=null,p}function u(p,h,g){return p.index=g,e?(g=p.alternate,g!==null?(g=g.index,g<h?(p.flags|=33554434,h):g):(p.flags|=33554434,h)):(p.flags|=1048576,h)}function c(p){return e&&p.alternate===null&&(p.flags|=33554434),p}function r(p,h,g,T){return h===null||h.tag!==6?(h=Xi(g,p.mode,T),h.return=p,h):(h=l(h,g),h.return=p,h)}function o(p,h,g,T){var U=g.type;return U===R?x(p,h,g.props.children,T,g.key):h!==null&&(h.elementType===U||typeof U=="object"&&U!==null&&U.$$typeof===fe&&yo(U)===h.type)?(h=l(h,g.props),pl(h,g),h.return=p,h):(h=Uu(g.type,g.key,g.props,null,p.mode,T),pl(h,g),h.return=p,h)}function m(p,h,g,T){return h===null||h.tag!==4||h.stateNode.containerInfo!==g.containerInfo||h.stateNode.implementation!==g.implementation?(h=Qi(g,p.mode,T),h.return=p,h):(h=l(h,g.children||[]),h.return=p,h)}function x(p,h,g,T,U){return h===null||h.tag!==7?(h=tn(g,p.mode,T,U),h.return=p,h):(h=l(h,g),h.return=p,h)}function w(p,h,g){if(typeof h=="string"&&h!==""||typeof h=="number"||typeof h=="bigint")return h=Xi(""+h,p.mode,g),h.return=p,h;if(typeof h=="object"&&h!==null){switch(h.$$typeof){case M:return g=Uu(h.type,h.key,h.props,null,p.mode,g),pl(g,h),g.return=p,g;case K:return h=Qi(h,p.mode,g),h.return=p,h;case fe:var T=h._init;return h=T(h._payload),w(p,h,g)}if(D(h)||Ne(h))return h=tn(h,p.mode,g,null),h.return=p,h;if(typeof h.then=="function")return w(p,vu(h),g);if(h.$$typeof===ue)return w(p,Mu(p,h),g);pu(p,h)}return null}function _(p,h,g,T){var U=h!==null?h.key:null;if(typeof g=="string"&&g!==""||typeof g=="number"||typeof g=="bigint")return U!==null?null:r(p,h,""+g,T);if(typeof g=="object"&&g!==null){switch(g.$$typeof){case M:return g.key===U?o(p,h,g,T):null;case K:return g.key===U?m(p,h,g,T):null;case fe:return U=g._init,g=U(g._payload),_(p,h,g,T)}if(D(g)||Ne(g))return U!==null?null:x(p,h,g,T,null);if(typeof g.then=="function")return _(p,h,vu(g),T);if(g.$$typeof===ue)return _(p,h,Mu(p,g),T);pu(p,g)}return null}function S(p,h,g,T,U){if(typeof T=="string"&&T!==""||typeof T=="number"||typeof T=="bigint")return p=p.get(g)||null,r(h,p,""+T,U);if(typeof T=="object"&&T!==null){switch(T.$$typeof){case M:return p=p.get(T.key===null?g:T.key)||null,o(h,p,T,U);case K:return p=p.get(T.key===null?g:T.key)||null,m(h,p,T,U);case fe:var ee=T._init;return T=ee(T._payload),S(p,h,g,T,U)}if(D(T)||Ne(T))return p=p.get(g)||null,x(h,p,T,U,null);if(typeof T.then=="function")return S(p,h,g,vu(T),U);if(T.$$typeof===ue)return S(p,h,g,Mu(h,T),U);pu(h,T)}return null}function k(p,h,g,T){for(var U=null,ee=null,C=h,L=h=0,Je=null;C!==null&&L<g.length;L++){C.index>L?(Je=C,C=null):Je=C.sibling;var oe=_(p,C,g[L],T);if(oe===null){C===null&&(C=Je);break}e&&C&&oe.alternate===null&&t(p,C),h=u(oe,h,L),ee===null?U=oe:ee.sibling=oe,ee=oe,C=Je}if(L===g.length)return a(p,C),se&&Qa(p,L),U;if(C===null){for(;L<g.length;L++)C=w(p,g[L],T),C!==null&&(h=u(C,h,L),ee===null?U=C:ee.sibling=C,ee=C);return se&&Qa(p,L),U}for(C=n(C);L<g.length;L++)Je=S(C,p,L,g[L],T),Je!==null&&(e&&Je.alternate!==null&&C.delete(Je.key===null?L:Je.key),h=u(Je,h,L),ee===null?U=Je:ee.sibling=Je,ee=Je);return e&&C.forEach(function(Ua){return t(p,Ua)}),se&&Qa(p,L),U}function V(p,h,g,T){if(g==null)throw Error(f(151));for(var U=null,ee=null,C=h,L=h=0,Je=null,oe=g.next();C!==null&&!oe.done;L++,oe=g.next()){C.index>L?(Je=C,C=null):Je=C.sibling;var Ua=_(p,C,oe.value,T);if(Ua===null){C===null&&(C=Je);break}e&&C&&Ua.alternate===null&&t(p,C),h=u(Ua,h,L),ee===null?U=Ua:ee.sibling=Ua,ee=Ua,C=Je}if(oe.done)return a(p,C),se&&Qa(p,L),U;if(C===null){for(;!oe.done;L++,oe=g.next())oe=w(p,oe.value,T),oe!==null&&(h=u(oe,h,L),ee===null?U=oe:ee.sibling=oe,ee=oe);return se&&Qa(p,L),U}for(C=n(C);!oe.done;L++,oe=g.next())oe=S(C,p,L,oe.value,T),oe!==null&&(e&&oe.alternate!==null&&C.delete(oe.key===null?L:oe.key),h=u(oe,h,L),ee===null?U=oe:ee.sibling=oe,ee=oe);return e&&C.forEach(function(A0){return t(p,A0)}),se&&Qa(p,L),U}function Oe(p,h,g,T){if(typeof g=="object"&&g!==null&&g.type===R&&g.key===null&&(g=g.props.children),typeof g=="object"&&g!==null){switch(g.$$typeof){case M:e:{for(var U=g.key;h!==null;){if(h.key===U){if(U=g.type,U===R){if(h.tag===7){a(p,h.sibling),T=l(h,g.props.children),T.return=p,p=T;break e}}else if(h.elementType===U||typeof U=="object"&&U!==null&&U.$$typeof===fe&&yo(U)===h.type){a(p,h.sibling),T=l(h,g.props),pl(T,g),T.return=p,p=T;break e}a(p,h);break}else t(p,h);h=h.sibling}g.type===R?(T=tn(g.props.children,p.mode,T,g.key),T.return=p,p=T):(T=Uu(g.type,g.key,g.props,null,p.mode,T),pl(T,g),T.return=p,p=T)}return c(p);case K:e:{for(U=g.key;h!==null;){if(h.key===U)if(h.tag===4&&h.stateNode.containerInfo===g.containerInfo&&h.stateNode.implementation===g.implementation){a(p,h.sibling),T=l(h,g.children||[]),T.return=p,p=T;break e}else{a(p,h);break}else t(p,h);h=h.sibling}T=Qi(g,p.mode,T),T.return=p,p=T}return c(p);case fe:return U=g._init,g=U(g._payload),Oe(p,h,g,T)}if(D(g))return k(p,h,g,T);if(Ne(g)){if(U=Ne(g),typeof U!="function")throw Error(f(150));return g=U.call(g),V(p,h,g,T)}if(typeof g.then=="function")return Oe(p,h,vu(g),T);if(g.$$typeof===ue)return Oe(p,h,Mu(p,g),T);pu(p,g)}return typeof g=="string"&&g!==""||typeof g=="number"||typeof g=="bigint"?(g=""+g,h!==null&&h.tag===6?(a(p,h.sibling),T=l(h,g),T.return=p,p=T):(a(p,h),T=Xi(g,p.mode,T),T.return=p,p=T),c(p)):a(p,h)}return function(p,h,g,T){try{vl=0;var U=Oe(p,h,g,T);return En=null,U}catch(C){if(C===hl)throw C;var ee=Rt(29,C,null,p.mode);return ee.lanes=T,ee.return=p,ee}finally{}}}var Va=So(!0),xo=So(!1),An=re(null),gu=re(0);function To(e,t){e=ca,ve(gu,e),ve(An,t),ca=e|t.baseLanes}function Wc(){ve(gu,ca),ve(An,An.current)}function Fc(){ca=gu.current,Ee(An),Ee(gu)}var wt=re(null),Bt=null;function pa(e){var t=e.alternate;ve(qe,qe.current&1),ve(wt,e),Bt===null&&(t===null||An.current!==null||t.memoizedState!==null)&&(Bt=e)}function Eo(e){if(e.tag===22){if(ve(qe,qe.current),ve(wt,e),Bt===null){var t=e.alternate;t!==null&&t.memoizedState!==null&&(Bt=e)}}else ga()}function ga(){ve(qe,qe.current),ve(wt,wt.current)}function Wt(e){Ee(wt),Bt===e&&(Bt=null),Ee(qe)}var qe=re(0);function _u(e){for(var t=e;t!==null;){if(t.tag===13){var a=t.memoizedState;if(a!==null&&(a=a.dehydrated,a===null||a.data==="$?"||a.data==="$!"))return t}else if(t.tag===19&&t.memoizedProps.revealOrder!==void 0){if((t.flags&128)!==0)return t}else if(t.child!==null){t.child.return=t,t=t.child;continue}if(t===e)break;for(;t.sibling===null;){if(t.return===null||t.return===e)return null;t=t.return}t.sibling.return=t.return,t=t.sibling}return null}var dv=typeof AbortController<"u"?AbortController:function(){var e=[],t=this.signal={aborted:!1,addEventListener:function(a,n){e.push(n)}};this.abort=function(){t.aborted=!0,e.forEach(function(a){return a()})}},hv=i.unstable_scheduleCallback,mv=i.unstable_NormalPriority,Ye={$$typeof:ue,Consumer:null,Provider:null,_currentValue:null,_currentValue2:null,_threadCount:0};function Pc(){return{controller:new dv,data:new Map,refCount:0}}function gl(e){e.refCount--,e.refCount===0&&hv(mv,function(){e.controller.abort()})}var _l=null,Ic=0,wn=0,Nn=null;function vv(e,t){if(_l===null){var a=_l=[];Ic=0,wn=ur(),Nn={status:"pending",value:void 0,then:function(n){a.push(n)}}}return Ic++,t.then(Ao,Ao),t}function Ao(){if(--Ic===0&&_l!==null){Nn!==null&&(Nn.status="fulfilled");var e=_l;_l=null,wn=0,Nn=null;for(var t=0;t<e.length;t++)(0,e[t])()}}function pv(e,t){var a=[],n={status:"pending",value:null,reason:null,then:function(l){a.push(l)}};return e.then(function(){n.status="fulfilled",n.value=t;for(var l=0;l<a.length;l++)(0,a[l])(t)},function(l){for(n.status="rejected",n.reason=l,l=0;l<a.length;l++)(0,a[l])(void 0)}),n}var wo=H.S;H.S=function(e,t){typeof t=="object"&&t!==null&&typeof t.then=="function"&&vv(e,t),wo!==null&&wo(e,t)};var Ka=re(null);function ei(){var e=Ka.current;return e!==null?e:ye.pooledCache}function bu(e,t){t===null?ve(Ka,Ka.current):ve(Ka,t.pool)}function No(){var e=ei();return e===null?null:{parent:Ye._currentValue,pool:e}}var _a=0,F=null,pe=null,Ue=null,yu=!1,zn=!1,Ja=!1,Su=0,bl=0,Rn=null,gv=0;function je(){throw Error(f(321))}function ti(e,t){if(t===null)return!1;for(var a=0;a<t.length&&a<e.length;a++)if(!mt(e[a],t[a]))return!1;return!0}function ai(e,t,a,n,l,u){return _a=u,F=t,t.memoizedState=null,t.updateQueue=null,t.lanes=0,H.H=e===null||e.memoizedState===null?$a:ba,Ja=!1,u=a(n,l),Ja=!1,zn&&(u=Ro(t,a,n,l)),zo(e),u}function zo(e){H.H=qt;var t=pe!==null&&pe.next!==null;if(_a=0,Ue=pe=F=null,yu=!1,bl=0,Rn=null,t)throw Error(f(300));e===null||Ve||(e=e.dependencies,e!==null&&Ou(e)&&(Ve=!0))}function Ro(e,t,a,n){F=e;var l=0;do{if(zn&&(Rn=null),bl=0,zn=!1,25<=l)throw Error(f(301));if(l+=1,Ue=pe=null,e.updateQueue!=null){var u=e.updateQueue;u.lastEffect=null,u.events=null,u.stores=null,u.memoCache!=null&&(u.memoCache.index=0)}H.H=Wa,u=t(a,n)}while(zn);return u}function _v(){var e=H.H,t=e.useState()[0];return t=typeof t.then=="function"?yl(t):t,e=e.useState()[0],(pe!==null?pe.memoizedState:null)!==e&&(F.flags|=1024),t}function ni(){var e=Su!==0;return Su=0,e}function li(e,t,a){t.updateQueue=e.updateQueue,t.flags&=-2053,e.lanes&=~a}function ui(e){if(yu){for(e=e.memoizedState;e!==null;){var t=e.queue;t!==null&&(t.pending=null),e=e.next}yu=!1}_a=0,Ue=pe=F=null,zn=!1,bl=Su=0,Rn=null}function ot(){var e={memoizedState:null,baseState:null,baseQueue:null,queue:null,next:null};return Ue===null?F.memoizedState=Ue=e:Ue=Ue.next=e,Ue}function ke(){if(pe===null){var e=F.alternate;e=e!==null?e.memoizedState:null}else e=pe.next;var t=Ue===null?F.memoizedState:Ue.next;if(t!==null)Ue=t,pe=e;else{if(e===null)throw F.alternate===null?Error(f(467)):Error(f(310));pe=e,e={memoizedState:pe.memoizedState,baseState:pe.baseState,baseQueue:pe.baseQueue,queue:pe.queue,next:null},Ue===null?F.memoizedState=Ue=e:Ue=Ue.next=e}return Ue}var xu;xu=function(){return{lastEffect:null,events:null,stores:null,memoCache:null}};function yl(e){var t=bl;return bl+=1,Rn===null&&(Rn=[]),e=_o(Rn,e,t),t=F,(Ue===null?t.memoizedState:Ue.next)===null&&(t=t.alternate,H.H=t===null||t.memoizedState===null?$a:ba),e}function Tu(e){if(e!==null&&typeof e=="object"){if(typeof e.then=="function")return yl(e);if(e.$$typeof===ue)return lt(e)}throw Error(f(438,String(e)))}function ci(e){var t=null,a=F.updateQueue;if(a!==null&&(t=a.memoCache),t==null){var n=F.alternate;n!==null&&(n=n.updateQueue,n!==null&&(n=n.memoCache,n!=null&&(t={data:n.data.map(function(l){return l.slice()}),index:0})))}if(t==null&&(t={data:[],index:0}),a===null&&(a=xu(),F.updateQueue=a),a.memoCache=t,a=t.data[t.index],a===void 0)for(a=t.data[t.index]=Array(e),n=0;n<e;n++)a[n]=Ge;return t.index++,a}function Ft(e,t){return typeof t=="function"?t(e):t}function Eu(e){var t=ke();return ii(t,pe,e)}function ii(e,t,a){var n=e.queue;if(n===null)throw Error(f(311));n.lastRenderedReducer=a;var l=e.baseQueue,u=n.pending;if(u!==null){if(l!==null){var c=l.next;l.next=u.next,u.next=c}t.baseQueue=l=u,n.pending=null}if(u=e.baseState,l===null)e.memoizedState=u;else{t=l.next;var r=c=null,o=null,m=t,x=!1;do{var w=m.lane&-536870913;if(w!==m.lane?(ie&w)===w:(_a&w)===w){var _=m.revertLane;if(_===0)o!==null&&(o=o.next={lane:0,revertLane:0,action:m.action,hasEagerState:m.hasEagerState,eagerState:m.eagerState,next:null}),w===wn&&(x=!0);else if((_a&_)===_){m=m.next,_===wn&&(x=!0);continue}else w={lane:0,revertLane:m.revertLane,action:m.action,hasEagerState:m.hasEagerState,eagerState:m.eagerState,next:null},o===null?(r=o=w,c=u):o=o.next=w,F.lanes|=_,za|=_;w=m.action,Ja&&a(u,w),u=m.hasEagerState?m.eagerState:a(u,w)}else _={lane:w,revertLane:m.revertLane,action:m.action,hasEagerState:m.hasEagerState,eagerState:m.eagerState,next:null},o===null?(r=o=_,c=u):o=o.next=_,F.lanes|=w,za|=w;m=m.next}while(m!==null&&m!==t);if(o===null?c=u:o.next=r,!mt(u,e.memoizedState)&&(Ve=!0,x&&(a=Nn,a!==null)))throw a;e.memoizedState=u,e.baseState=c,e.baseQueue=o,n.lastRenderedState=u}return l===null&&(n.lanes=0),[e.memoizedState,n.dispatch]}function ri(e){var t=ke(),a=t.queue;if(a===null)throw Error(f(311));a.lastRenderedReducer=e;var n=a.dispatch,l=a.pending,u=t.memoizedState;if(l!==null){a.pending=null;var c=l=l.next;do u=e(u,c.action),c=c.next;while(c!==l);mt(u,t.memoizedState)||(Ve=!0),t.memoizedState=u,t.baseQueue===null&&(t.baseState=u),a.lastRenderedState=u}return[u,n]}function Oo(e,t,a){var n=F,l=ke(),u=se;if(u){if(a===void 0)throw Error(f(407));a=a()}else a=t();var c=!mt((pe||l).memoizedState,a);if(c&&(l.memoizedState=a,Ve=!0),l=l.queue,fi(Do.bind(null,n,l,e),[e]),l.getSnapshot!==t||c||Ue!==null&&Ue.memoizedState.tag&1){if(n.flags|=2048,On(9,jo.bind(null,n,l,a,t),{destroy:void 0},null),ye===null)throw Error(f(349));u||(_a&60)!==0||Mo(n,t,a)}return a}function Mo(e,t,a){e.flags|=16384,e={getSnapshot:t,value:a},t=F.updateQueue,t===null?(t=xu(),F.updateQueue=t,t.stores=[e]):(a=t.stores,a===null?t.stores=[e]:a.push(e))}function jo(e,t,a,n){t.value=a,t.getSnapshot=n,Uo(t)&&ko(e)}function Do(e,t,a){return a(function(){Uo(t)&&ko(e)})}function Uo(e){var t=e.getSnapshot;e=e.value;try{var a=t();return!mt(e,a)}catch{return!0}}function ko(e){var t=va(e,2);t!==null&&ct(t,e,2)}function si(e){var t=ot();if(typeof e=="function"){var a=e;if(e=a(),Ja){da(!0);try{a()}finally{da(!1)}}}return t.memoizedState=t.baseState=e,t.queue={pending:null,lanes:0,dispatch:null,lastRenderedReducer:Ft,lastRenderedState:e},t}function Co(e,t,a,n){return e.baseState=a,ii(e,pe,typeof n=="function"?n:Ft)}function bv(e,t,a,n,l){if(Nu(e))throw Error(f(485));if(e=t.action,e!==null){var u={payload:l,action:e,next:null,isTransition:!0,status:"pending",value:null,reason:null,listeners:[],then:function(c){u.listeners.push(c)}};H.T!==null?a(!0):u.isTransition=!1,n(u),a=t.pending,a===null?(u.next=t.pending=u,Ho(t,u)):(u.next=a.next,t.pending=a.next=u)}}function Ho(e,t){var a=t.action,n=t.payload,l=e.state;if(t.isTransition){var u=H.T,c={};H.T=c;try{var r=a(l,n),o=H.S;o!==null&&o(c,r),Bo(e,t,r)}catch(m){oi(e,t,m)}finally{H.T=u}}else try{u=a(l,n),Bo(e,t,u)}catch(m){oi(e,t,m)}}function Bo(e,t,a){a!==null&&typeof a=="object"&&typeof a.then=="function"?a.then(function(n){qo(e,t,n)},function(n){return oi(e,t,n)}):qo(e,t,a)}function qo(e,t,a){t.status="fulfilled",t.value=a,Yo(t),e.state=a,t=e.pending,t!==null&&(a=t.next,a===t?e.pending=null:(a=a.next,t.next=a,Ho(e,a)))}function oi(e,t,a){var n=e.pending;if(e.pending=null,n!==null){n=n.next;do t.status="rejected",t.reason=a,Yo(t),t=t.next;while(t!==n)}e.action=null}function Yo(e){e=e.listeners;for(var t=0;t<e.length;t++)(0,e[t])()}function Go(e,t){return t}function Lo(e,t){if(se){var a=ye.formState;if(a!==null){e:{var n=F;if(se){if(We){t:{for(var l=We,u=Ht;l.nodeType!==8;){if(!u){l=null;break t}if(l=kt(l.nextSibling),l===null){l=null;break t}}u=l.data,l=u==="F!"||u==="F"?l:null}if(l){We=kt(l.nextSibling),n=l.data==="F!";break e}}Za(n)}n=!1}n&&(t=a[0])}}return a=ot(),a.memoizedState=a.baseState=t,n={pending:null,lanes:0,dispatch:null,lastRenderedReducer:Go,lastRenderedState:t},a.queue=n,a=cf.bind(null,F,n),n.dispatch=a,n=si(!1),u=pi.bind(null,F,!1,n.queue),n=ot(),l={state:t,dispatch:null,action:e,pending:null},n.queue=l,a=bv.bind(null,F,l,u,a),l.dispatch=a,n.memoizedState=e,[t,a,!1]}function Xo(e){var t=ke();return Qo(t,pe,e)}function Qo(e,t,a){t=ii(e,t,Go)[0],e=Eu(Ft)[0],t=typeof t=="object"&&t!==null&&typeof t.then=="function"?yl(t):t;var n=ke(),l=n.queue,u=l.dispatch;return a!==n.memoizedState&&(F.flags|=2048,On(9,yv.bind(null,l,a),{destroy:void 0},null)),[t,u,e]}function yv(e,t){e.action=t}function Zo(e){var t=ke(),a=pe;if(a!==null)return Qo(t,a,e);ke(),t=t.memoizedState,a=ke();var n=a.queue.dispatch;return a.memoizedState=e,[t,n,!1]}function On(e,t,a,n){return e={tag:e,create:t,inst:a,deps:n,next:null},t=F.updateQueue,t===null&&(t=xu(),F.updateQueue=t),a=t.lastEffect,a===null?t.lastEffect=e.next=e:(n=a.next,a.next=e,e.next=n,t.lastEffect=e),e}function Vo(){return ke().memoizedState}function Au(e,t,a,n){var l=ot();F.flags|=e,l.memoizedState=On(1|t,a,{destroy:void 0},n===void 0?null:n)}function wu(e,t,a,n){var l=ke();n=n===void 0?null:n;var u=l.memoizedState.inst;pe!==null&&n!==null&&ti(n,pe.memoizedState.deps)?l.memoizedState=On(t,a,u,n):(F.flags|=e,l.memoizedState=On(1|t,a,u,n))}function Ko(e,t){Au(8390656,8,e,t)}function fi(e,t){wu(2048,8,e,t)}function Jo(e,t){return wu(4,2,e,t)}function $o(e,t){return wu(4,4,e,t)}function Wo(e,t){if(typeof t=="function"){e=e();var a=t(e);return function(){typeof a=="function"?a():t(null)}}if(t!=null)return e=e(),t.current=e,function(){t.current=null}}function Fo(e,t,a){a=a!=null?a.concat([e]):null,wu(4,4,Wo.bind(null,t,e),a)}function di(){}function Po(e,t){var a=ke();t=t===void 0?null:t;var n=a.memoizedState;return t!==null&&ti(t,n[1])?n[0]:(a.memoizedState=[e,t],e)}function Io(e,t){var a=ke();t=t===void 0?null:t;var n=a.memoizedState;if(t!==null&&ti(t,n[1]))return n[0];if(n=e(),Ja){da(!0);try{e()}finally{da(!1)}}return a.memoizedState=[n,t],n}function hi(e,t,a){return a===void 0||(_a&1073741824)!==0?e.memoizedState=t:(e.memoizedState=a,e=ad(),F.lanes|=e,za|=e,a)}function ef(e,t,a,n){return mt(a,t)?a:An.current!==null?(e=hi(e,a,n),mt(e,t)||(Ve=!0),e):(_a&42)===0?(Ve=!0,e.memoizedState=a):(e=ad(),F.lanes|=e,za|=e,t)}function tf(e,t,a,n,l){var u=j.p;j.p=u!==0&&8>u?u:8;var c=H.T,r={};H.T=r,pi(e,!1,t,a);try{var o=l(),m=H.S;if(m!==null&&m(r,o),o!==null&&typeof o=="object"&&typeof o.then=="function"){var x=pv(o,n);Sl(e,t,x,_t(e))}else Sl(e,t,n,_t(e))}catch(w){Sl(e,t,{then:function(){},status:"rejected",reason:w},_t())}finally{j.p=u,H.T=c}}function Sv(){}function mi(e,t,a,n){if(e.tag!==5)throw Error(f(476));var l=af(e).queue;tf(e,l,t,ne,a===null?Sv:function(){return nf(e),a(n)})}function af(e){var t=e.memoizedState;if(t!==null)return t;t={memoizedState:ne,baseState:ne,baseQueue:null,queue:{pending:null,lanes:0,dispatch:null,lastRenderedReducer:Ft,lastRenderedState:ne},next:null};var a={};return t.next={memoizedState:a,baseState:a,baseQueue:null,queue:{pending:null,lanes:0,dispatch:null,lastRenderedReducer:Ft,lastRenderedState:a},next:null},e.memoizedState=t,e=e.alternate,e!==null&&(e.memoizedState=t),t}function nf(e){var t=af(e).next.queue;Sl(e,t,{},_t())}function vi(){return lt(Gl)}function lf(){return ke().memoizedState}function uf(){return ke().memoizedState}function xv(e){for(var t=e.return;t!==null;){switch(t.tag){case 24:case 3:var a=_t();e=xa(a);var n=Ta(t,e,a);n!==null&&(ct(n,t,a),El(n,t,a)),t={cache:Pc()},e.payload=t;return}t=t.return}}function Tv(e,t,a){var n=_t();a={lane:n,revertLane:0,action:a,hasEagerState:!1,eagerState:null,next:null},Nu(e)?rf(t,a):(a=Zc(e,t,a,n),a!==null&&(ct(a,e,n),sf(a,t,n)))}function cf(e,t,a){var n=_t();Sl(e,t,a,n)}function Sl(e,t,a,n){var l={lane:n,revertLane:0,action:a,hasEagerState:!1,eagerState:null,next:null};if(Nu(e))rf(t,l);else{var u=e.alternate;if(e.lanes===0&&(u===null||u.lanes===0)&&(u=t.lastRenderedReducer,u!==null))try{var c=t.lastRenderedState,r=u(c,a);if(l.hasEagerState=!0,l.eagerState=r,mt(r,c))return ou(e,t,l,0),ye===null&&su(),!1}catch{}finally{}if(a=Zc(e,t,l,n),a!==null)return ct(a,e,n),sf(a,t,n),!0}return!1}function pi(e,t,a,n){if(n={lane:2,revertLane:ur(),action:n,hasEagerState:!1,eagerState:null,next:null},Nu(e)){if(t)throw Error(f(479))}else t=Zc(e,a,n,2),t!==null&&ct(t,e,2)}function Nu(e){var t=e.alternate;return e===F||t!==null&&t===F}function rf(e,t){zn=yu=!0;var a=e.pending;a===null?t.next=t:(t.next=a.next,a.next=t),e.pending=t}function sf(e,t,a){if((a&4194176)!==0){var n=t.lanes;n&=e.pendingLanes,a|=n,t.lanes=a,_s(e,a)}}var qt={readContext:lt,use:Tu,useCallback:je,useContext:je,useEffect:je,useImperativeHandle:je,useLayoutEffect:je,useInsertionEffect:je,useMemo:je,useReducer:je,useRef:je,useState:je,useDebugValue:je,useDeferredValue:je,useTransition:je,useSyncExternalStore:je,useId:je};qt.useCacheRefresh=je,qt.useMemoCache=je,qt.useHostTransitionStatus=je,qt.useFormState=je,qt.useActionState=je,qt.useOptimistic=je;var $a={readContext:lt,use:Tu,useCallback:function(e,t){return ot().memoizedState=[e,t===void 0?null:t],e},useContext:lt,useEffect:Ko,useImperativeHandle:function(e,t,a){a=a!=null?a.concat([e]):null,Au(4194308,4,Wo.bind(null,t,e),a)},useLayoutEffect:function(e,t){return Au(4194308,4,e,t)},useInsertionEffect:function(e,t){Au(4,2,e,t)},useMemo:function(e,t){var a=ot();t=t===void 0?null:t;var n=e();if(Ja){da(!0);try{e()}finally{da(!1)}}return a.memoizedState=[n,t],n},useReducer:function(e,t,a){var n=ot();if(a!==void 0){var l=a(t);if(Ja){da(!0);try{a(t)}finally{da(!1)}}}else l=t;return n.memoizedState=n.baseState=l,e={pending:null,lanes:0,dispatch:null,lastRenderedReducer:e,lastRenderedState:l},n.queue=e,e=e.dispatch=Tv.bind(null,F,e),[n.memoizedState,e]},useRef:function(e){var t=ot();return e={current:e},t.memoizedState=e},useState:function(e){e=si(e);var t=e.queue,a=cf.bind(null,F,t);return t.dispatch=a,[e.memoizedState,a]},useDebugValue:di,useDeferredValue:function(e,t){var a=ot();return hi(a,e,t)},useTransition:function(){var e=si(!1);return e=tf.bind(null,F,e.queue,!0,!1),ot().memoizedState=e,[!1,e]},useSyncExternalStore:function(e,t,a){var n=F,l=ot();if(se){if(a===void 0)throw Error(f(407));a=a()}else{if(a=t(),ye===null)throw Error(f(349));(ie&60)!==0||Mo(n,t,a)}l.memoizedState=a;var u={value:a,getSnapshot:t};return l.queue=u,Ko(Do.bind(null,n,u,e),[e]),n.flags|=2048,On(9,jo.bind(null,n,u,a,t),{destroy:void 0},null),a},useId:function(){var e=ot(),t=ye.identifierPrefix;if(se){var a=$t,n=Jt;a=(n&~(1<<32-ht(n)-1)).toString(32)+a,t=":"+t+"R"+a,a=Su++,0<a&&(t+="H"+a.toString(32)),t+=":"}else a=gv++,t=":"+t+"r"+a.toString(32)+":";return e.memoizedState=t},useCacheRefresh:function(){return ot().memoizedState=xv.bind(null,F)}};$a.useMemoCache=ci,$a.useHostTransitionStatus=vi,$a.useFormState=Lo,$a.useActionState=Lo,$a.useOptimistic=function(e){var t=ot();t.memoizedState=t.baseState=e;var a={pending:null,lanes:0,dispatch:null,lastRenderedReducer:null,lastRenderedState:null};return t.queue=a,t=pi.bind(null,F,!0,a),a.dispatch=t,[e,t]};var ba={readContext:lt,use:Tu,useCallback:Po,useContext:lt,useEffect:fi,useImperativeHandle:Fo,useInsertionEffect:Jo,useLayoutEffect:$o,useMemo:Io,useReducer:Eu,useRef:Vo,useState:function(){return Eu(Ft)},useDebugValue:di,useDeferredValue:function(e,t){var a=ke();return ef(a,pe.memoizedState,e,t)},useTransition:function(){var e=Eu(Ft)[0],t=ke().memoizedState;return[typeof e=="boolean"?e:yl(e),t]},useSyncExternalStore:Oo,useId:lf};ba.useCacheRefresh=uf,ba.useMemoCache=ci,ba.useHostTransitionStatus=vi,ba.useFormState=Xo,ba.useActionState=Xo,ba.useOptimistic=function(e,t){var a=ke();return Co(a,pe,e,t)};var Wa={readContext:lt,use:Tu,useCallback:Po,useContext:lt,useEffect:fi,useImperativeHandle:Fo,useInsertionEffect:Jo,useLayoutEffect:$o,useMemo:Io,useReducer:ri,useRef:Vo,useState:function(){return ri(Ft)},useDebugValue:di,useDeferredValue:function(e,t){var a=ke();return pe===null?hi(a,e,t):ef(a,pe.memoizedState,e,t)},useTransition:function(){var e=ri(Ft)[0],t=ke().memoizedState;return[typeof e=="boolean"?e:yl(e),t]},useSyncExternalStore:Oo,useId:lf};Wa.useCacheRefresh=uf,Wa.useMemoCache=ci,Wa.useHostTransitionStatus=vi,Wa.useFormState=Zo,Wa.useActionState=Zo,Wa.useOptimistic=function(e,t){var a=ke();return pe!==null?Co(a,pe,e,t):(a.baseState=e,[e,a.queue.dispatch])};function gi(e,t,a,n){t=e.memoizedState,a=a(n,t),a=a==null?t:P({},t,a),e.memoizedState=a,e.lanes===0&&(e.updateQueue.baseState=a)}var _i={isMounted:function(e){return(e=e._reactInternals)?A(e)===e:!1},enqueueSetState:function(e,t,a){e=e._reactInternals;var n=_t(),l=xa(n);l.payload=t,a!=null&&(l.callback=a),t=Ta(e,l,n),t!==null&&(ct(t,e,n),El(t,e,n))},enqueueReplaceState:function(e,t,a){e=e._reactInternals;var n=_t(),l=xa(n);l.tag=1,l.payload=t,a!=null&&(l.callback=a),t=Ta(e,l,n),t!==null&&(ct(t,e,n),El(t,e,n))},enqueueForceUpdate:function(e,t){e=e._reactInternals;var a=_t(),n=xa(a);n.tag=2,t!=null&&(n.callback=t),t=Ta(e,n,a),t!==null&&(ct(t,e,a),El(t,e,a))}};function of(e,t,a,n,l,u,c){return e=e.stateNode,typeof e.shouldComponentUpdate=="function"?e.shouldComponentUpdate(n,u,c):t.prototype&&t.prototype.isPureReactComponent?!rl(a,n)||!rl(l,u):!0}function ff(e,t,a,n){e=t.state,typeof t.componentWillReceiveProps=="function"&&t.componentWillReceiveProps(a,n),typeof t.UNSAFE_componentWillReceiveProps=="function"&&t.UNSAFE_componentWillReceiveProps(a,n),t.state!==e&&_i.enqueueReplaceState(t,t.state,null)}function Fa(e,t){var a=t;if("ref"in t){a={};for(var n in t)n!=="ref"&&(a[n]=t[n])}if(e=e.defaultProps){a===t&&(a=P({},a));for(var l in e)a[l]===void 0&&(a[l]=e[l])}return a}var zu=typeof reportError=="function"?reportError:function(e){if(typeof window=="object"&&typeof window.ErrorEvent=="function"){var t=new window.ErrorEvent("error",{bubbles:!0,cancelable:!0,message:typeof e=="object"&&e!==null&&typeof e.message=="string"?String(e.message):String(e),error:e});if(!window.dispatchEvent(t))return}else if(typeof process=="object"&&typeof process.emit=="function"){process.emit("uncaughtException",e);return}console.error(e)};function df(e){zu(e)}function hf(e){console.error(e)}function mf(e){zu(e)}function Ru(e,t){try{var a=e.onUncaughtError;a(t.value,{componentStack:t.stack})}catch(n){setTimeout(function(){throw n})}}function vf(e,t,a){try{var n=e.onCaughtError;n(a.value,{componentStack:a.stack,errorBoundary:t.tag===1?t.stateNode:null})}catch(l){setTimeout(function(){throw l})}}function bi(e,t,a){return a=xa(a),a.tag=3,a.payload={element:null},a.callback=function(){Ru(e,t)},a}function pf(e){return e=xa(e),e.tag=3,e}function gf(e,t,a,n){var l=a.type.getDerivedStateFromError;if(typeof l=="function"){var u=n.value;e.payload=function(){return l(u)},e.callback=function(){vf(t,a,n)}}var c=a.stateNode;c!==null&&typeof c.componentDidCatch=="function"&&(e.callback=function(){vf(t,a,n),typeof l!="function"&&(Ra===null?Ra=new Set([this]):Ra.add(this));var r=n.stack;this.componentDidCatch(n.value,{componentStack:r!==null?r:""})})}function Ev(e,t,a,n,l){if(a.flags|=32768,n!==null&&typeof n=="object"&&typeof n.then=="function"){if(t=a.alternate,t!==null&&Tl(t,a,l,!0),a=wt.current,a!==null){switch(a.tag){case 13:return Bt===null?er():a.alternate===null&&Re===0&&(Re=3),a.flags&=-257,a.flags|=65536,a.lanes=l,n===$c?a.flags|=16384:(t=a.updateQueue,t===null?a.updateQueue=new Set([n]):t.add(n),ar(e,n,l)),!1;case 22:return a.flags|=65536,n===$c?a.flags|=16384:(t=a.updateQueue,t===null?(t={transitions:null,markerInstances:null,retryQueue:new Set([n])},a.updateQueue=t):(a=t.retryQueue,a===null?t.retryQueue=new Set([n]):a.add(n)),ar(e,n,l)),!1}throw Error(f(435,a.tag))}return ar(e,n,l),er(),!1}if(se)return t=wt.current,t!==null?((t.flags&65536)===0&&(t.flags|=256),t.flags|=65536,t.lanes=l,n!==Jc&&(e=Error(f(422),{cause:n}),dl(Tt(e,a)))):(n!==Jc&&(t=Error(f(423),{cause:n}),dl(Tt(t,a))),e=e.current.alternate,e.flags|=65536,l&=-l,e.lanes|=l,n=Tt(n,a),l=bi(e.stateNode,n,l),Ui(e,l),Re!==4&&(Re=2)),!1;var u=Error(f(520),{cause:n});if(u=Tt(u,a),jl===null?jl=[u]:jl.push(u),Re!==4&&(Re=2),t===null)return!0;n=Tt(n,a),a=t;do{switch(a.tag){case 3:return a.flags|=65536,e=l&-l,a.lanes|=e,e=bi(a.stateNode,n,e),Ui(a,e),!1;case 1:if(t=a.type,u=a.stateNode,(a.flags&128)===0&&(typeof t.getDerivedStateFromError=="function"||u!==null&&typeof u.componentDidCatch=="function"&&(Ra===null||!Ra.has(u))))return a.flags|=65536,l&=-l,a.lanes|=l,l=pf(l),gf(l,e,a,n),Ui(a,l),!1}a=a.return}while(a!==null);return!1}var _f=Error(f(461)),Ve=!1;function Fe(e,t,a,n){t.child=e===null?xo(t,null,a,n):Va(t,e.child,a,n)}function bf(e,t,a,n,l){a=a.render;var u=t.ref;if("ref"in n){var c={};for(var r in n)r!=="ref"&&(c[r]=n[r])}else c=n;return Ia(t),n=ai(e,t,a,c,u,l),r=ni(),e!==null&&!Ve?(li(e,t,l),Pt(e,t,l)):(se&&r&&Vc(t),t.flags|=1,Fe(e,t,n,l),t.child)}function yf(e,t,a,n,l){if(e===null){var u=a.type;return typeof u=="function"&&!Li(u)&&u.defaultProps===void 0&&a.compare===null?(t.tag=15,t.type=u,Sf(e,t,u,n,l)):(e=Uu(a.type,null,n,t,t.mode,l),e.ref=t.ref,e.return=t,t.child=e)}if(u=e.child,!zi(e,l)){var c=u.memoizedProps;if(a=a.compare,a=a!==null?a:rl,a(c,n)&&e.ref===t.ref)return Pt(e,t,l)}return t.flags|=1,e=Na(u,n),e.ref=t.ref,e.return=t,t.child=e}function Sf(e,t,a,n,l){if(e!==null){var u=e.memoizedProps;if(rl(u,n)&&e.ref===t.ref)if(Ve=!1,t.pendingProps=n=u,zi(e,l))(e.flags&131072)!==0&&(Ve=!0);else return t.lanes=e.lanes,Pt(e,t,l)}return yi(e,t,a,n,l)}function xf(e,t,a){var n=t.pendingProps,l=n.children,u=(t.stateNode._pendingVisibility&2)!==0,c=e!==null?e.memoizedState:null;if(xl(e,t),n.mode==="hidden"||u){if((t.flags&128)!==0){if(n=c!==null?c.baseLanes|a:a,e!==null){for(l=t.child=e.child,u=0;l!==null;)u=u|l.lanes|l.childLanes,l=l.sibling;t.childLanes=u&~n}else t.childLanes=0,t.child=null;return Tf(e,t,n,a)}if((a&536870912)!==0)t.memoizedState={baseLanes:0,cachePool:null},e!==null&&bu(t,c!==null?c.cachePool:null),c!==null?To(t,c):Wc(),Eo(t);else return t.lanes=t.childLanes=536870912,Tf(e,t,c!==null?c.baseLanes|a:a,a)}else c!==null?(bu(t,c.cachePool),To(t,c),ga(),t.memoizedState=null):(e!==null&&bu(t,null),Wc(),ga());return Fe(e,t,l,a),t.child}function Tf(e,t,a,n){var l=ei();return l=l===null?null:{parent:Ye._currentValue,pool:l},t.memoizedState={baseLanes:a,cachePool:l},e!==null&&bu(t,null),Wc(),Eo(t),e!==null&&Tl(e,t,n,!0),null}function xl(e,t){var a=t.ref;if(a===null)e!==null&&e.ref!==null&&(t.flags|=2097664);else{if(typeof a!="function"&&typeof a!="object")throw Error(f(284));(e===null||e.ref!==a)&&(t.flags|=2097664)}}function yi(e,t,a,n,l){return Ia(t),a=ai(e,t,a,n,void 0,l),n=ni(),e!==null&&!Ve?(li(e,t,l),Pt(e,t,l)):(se&&n&&Vc(t),t.flags|=1,Fe(e,t,a,l),t.child)}function Ef(e,t,a,n,l,u){return Ia(t),t.updateQueue=null,a=Ro(t,n,a,l),zo(e),n=ni(),e!==null&&!Ve?(li(e,t,u),Pt(e,t,u)):(se&&n&&Vc(t),t.flags|=1,Fe(e,t,a,u),t.child)}function Af(e,t,a,n,l){if(Ia(t),t.stateNode===null){var u=Sn,c=a.contextType;typeof c=="object"&&c!==null&&(u=lt(c)),u=new a(n,u),t.memoizedState=u.state!==null&&u.state!==void 0?u.state:null,u.updater=_i,t.stateNode=u,u._reactInternals=t,u=t.stateNode,u.props=n,u.state=t.memoizedState,u.refs={},ji(t),c=a.contextType,u.context=typeof c=="object"&&c!==null?lt(c):Sn,u.state=t.memoizedState,c=a.getDerivedStateFromProps,typeof c=="function"&&(gi(t,a,c,n),u.state=t.memoizedState),typeof a.getDerivedStateFromProps=="function"||typeof u.getSnapshotBeforeUpdate=="function"||typeof u.UNSAFE_componentWillMount!="function"&&typeof u.componentWillMount!="function"||(c=u.state,typeof u.componentWillMount=="function"&&u.componentWillMount(),typeof u.UNSAFE_componentWillMount=="function"&&u.UNSAFE_componentWillMount(),c!==u.state&&_i.enqueueReplaceState(u,u.state,null),wl(t,n,u,l),Al(),u.state=t.memoizedState),typeof u.componentDidMount=="function"&&(t.flags|=4194308),n=!0}else if(e===null){u=t.stateNode;var r=t.memoizedProps,o=Fa(a,r);u.props=o;var m=u.context,x=a.contextType;c=Sn,typeof x=="object"&&x!==null&&(c=lt(x));var w=a.getDerivedStateFromProps;x=typeof w=="function"||typeof u.getSnapshotBeforeUpdate=="function",r=t.pendingProps!==r,x||typeof u.UNSAFE_componentWillReceiveProps!="function"&&typeof u.componentWillReceiveProps!="function"||(r||m!==c)&&ff(t,u,n,c),Sa=!1;var _=t.memoizedState;u.state=_,wl(t,n,u,l),Al(),m=t.memoizedState,r||_!==m||Sa?(typeof w=="function"&&(gi(t,a,w,n),m=t.memoizedState),(o=Sa||of(t,a,o,n,_,m,c))?(x||typeof u.UNSAFE_componentWillMount!="function"&&typeof u.componentWillMount!="function"||(typeof u.componentWillMount=="function"&&u.componentWillMount(),typeof u.UNSAFE_componentWillMount=="function"&&u.UNSAFE_componentWillMount()),typeof u.componentDidMount=="function"&&(t.flags|=4194308)):(typeof u.componentDidMount=="function"&&(t.flags|=4194308),t.memoizedProps=n,t.memoizedState=m),u.props=n,u.state=m,u.context=c,n=o):(typeof u.componentDidMount=="function"&&(t.flags|=4194308),n=!1)}else{u=t.stateNode,Di(e,t),c=t.memoizedProps,x=Fa(a,c),u.props=x,w=t.pendingProps,_=u.context,m=a.contextType,o=Sn,typeof m=="object"&&m!==null&&(o=lt(m)),r=a.getDerivedStateFromProps,(m=typeof r=="function"||typeof u.getSnapshotBeforeUpdate=="function")||typeof u.UNSAFE_componentWillReceiveProps!="function"&&typeof u.componentWillReceiveProps!="function"||(c!==w||_!==o)&&ff(t,u,n,o),Sa=!1,_=t.memoizedState,u.state=_,wl(t,n,u,l),Al();var S=t.memoizedState;c!==w||_!==S||Sa||e!==null&&e.dependencies!==null&&Ou(e.dependencies)?(typeof r=="function"&&(gi(t,a,r,n),S=t.memoizedState),(x=Sa||of(t,a,x,n,_,S,o)||e!==null&&e.dependencies!==null&&Ou(e.dependencies))?(m||typeof u.UNSAFE_componentWillUpdate!="function"&&typeof u.componentWillUpdate!="function"||(typeof u.componentWillUpdate=="function"&&u.componentWillUpdate(n,S,o),typeof u.UNSAFE_componentWillUpdate=="function"&&u.UNSAFE_componentWillUpdate(n,S,o)),typeof u.componentDidUpdate=="function"&&(t.flags|=4),typeof u.getSnapshotBeforeUpdate=="function"&&(t.flags|=1024)):(typeof u.componentDidUpdate!="function"||c===e.memoizedProps&&_===e.memoizedState||(t.flags|=4),typeof u.getSnapshotBeforeUpdate!="function"||c===e.memoizedProps&&_===e.memoizedState||(t.flags|=1024),t.memoizedProps=n,t.memoizedState=S),u.props=n,u.state=S,u.context=o,n=x):(typeof u.componentDidUpdate!="function"||c===e.memoizedProps&&_===e.memoizedState||(t.flags|=4),typeof u.getSnapshotBeforeUpdate!="function"||c===e.memoizedProps&&_===e.memoizedState||(t.flags|=1024),n=!1)}return u=n,xl(e,t),n=(t.flags&128)!==0,u||n?(u=t.stateNode,a=n&&typeof a.getDerivedStateFromError!="function"?null:u.render(),t.flags|=1,e!==null&&n?(t.child=Va(t,e.child,null,l),t.child=Va(t,null,a,l)):Fe(e,t,a,l),t.memoizedState=u.state,e=t.child):e=Pt(e,t,l),e}function wf(e,t,a,n){return fl(),t.flags|=256,Fe(e,t,a,n),t.child}var Si={dehydrated:null,treeContext:null,retryLane:0};function xi(e){return{baseLanes:e,cachePool:No()}}function Ti(e,t,a){return e=e!==null?e.childLanes&~a:0,t&&(e|=Ot),e}function Nf(e,t,a){var n=t.pendingProps,l=!1,u=(t.flags&128)!==0,c;if((c=u)||(c=e!==null&&e.memoizedState===null?!1:(qe.current&2)!==0),c&&(l=!0,t.flags&=-129),c=(t.flags&32)!==0,t.flags&=-33,e===null){if(se){if(l?pa(t):ga(),se){var r=We,o;if(o=r){e:{for(o=r,r=Ht;o.nodeType!==8;){if(!r){r=null;break e}if(o=kt(o.nextSibling),o===null){r=null;break e}}r=o}r!==null?(t.memoizedState={dehydrated:r,treeContext:Xa!==null?{id:Jt,overflow:$t}:null,retryLane:536870912},o=Rt(18,null,null,0),o.stateNode=r,o.return=t,t.child=o,ut=t,We=null,o=!0):o=!1}o||Za(t)}if(r=t.memoizedState,r!==null&&(r=r.dehydrated,r!==null))return r.data==="$!"?t.lanes=16:t.lanes=536870912,null;Wt(t)}return r=n.children,n=n.fallback,l?(ga(),l=t.mode,r=Ai({mode:"hidden",children:r},l),n=tn(n,l,a,null),r.return=t,n.return=t,r.sibling=n,t.child=r,l=t.child,l.memoizedState=xi(a),l.childLanes=Ti(e,c,a),t.memoizedState=Si,n):(pa(t),Ei(t,r))}if(o=e.memoizedState,o!==null&&(r=o.dehydrated,r!==null)){if(u)t.flags&256?(pa(t),t.flags&=-257,t=wi(e,t,a)):t.memoizedState!==null?(ga(),t.child=e.child,t.flags|=128,t=null):(ga(),l=n.fallback,r=t.mode,n=Ai({mode:"visible",children:n.children},r),l=tn(l,r,a,null),l.flags|=2,n.return=t,l.return=t,n.sibling=l,t.child=n,Va(t,e.child,null,a),n=t.child,n.memoizedState=xi(a),n.childLanes=Ti(e,c,a),t.memoizedState=Si,t=l);else if(pa(t),r.data==="$!"){if(c=r.nextSibling&&r.nextSibling.dataset,c)var m=c.dgst;c=m,n=Error(f(419)),n.stack="",n.digest=c,dl({value:n,source:null,stack:null}),t=wi(e,t,a)}else if(Ve||Tl(e,t,a,!1),c=(a&e.childLanes)!==0,Ve||c){if(c=ye,c!==null){if(n=a&-a,(n&42)!==0)n=1;else switch(n){case 2:n=1;break;case 8:n=4;break;case 32:n=16;break;case 128:case 256:case 512:case 1024:case 2048:case 4096:case 8192:case 16384:case 32768:case 65536:case 131072:case 262144:case 524288:case 1048576:case 2097152:case 4194304:case 8388608:case 16777216:case 33554432:n=64;break;case 268435456:n=134217728;break;default:n=0}if(n=(n&(c.suspendedLanes|a))!==0?0:n,n!==0&&n!==o.retryLane)throw o.retryLane=n,va(e,n),ct(c,e,n),_f}r.data==="$?"||er(),t=wi(e,t,a)}else r.data==="$?"?(t.flags|=128,t.child=e.child,t=qv.bind(null,e),r._reactRetry=t,t=null):(e=o.treeContext,We=kt(r.nextSibling),ut=t,se=!0,Dt=null,Ht=!1,e!==null&&(Et[At++]=Jt,Et[At++]=$t,Et[At++]=Xa,Jt=e.id,$t=e.overflow,Xa=t),t=Ei(t,n.children),t.flags|=4096);return t}return l?(ga(),l=n.fallback,r=t.mode,o=e.child,m=o.sibling,n=Na(o,{mode:"hidden",children:n.children}),n.subtreeFlags=o.subtreeFlags&31457280,m!==null?l=Na(m,l):(l=tn(l,r,a,null),l.flags|=2),l.return=t,n.return=t,n.sibling=l,t.child=n,n=l,l=t.child,r=e.child.memoizedState,r===null?r=xi(a):(o=r.cachePool,o!==null?(m=Ye._currentValue,o=o.parent!==m?{parent:m,pool:m}:o):o=No(),r={baseLanes:r.baseLanes|a,cachePool:o}),l.memoizedState=r,l.childLanes=Ti(e,c,a),t.memoizedState=Si,n):(pa(t),a=e.child,e=a.sibling,a=Na(a,{mode:"visible",children:n.children}),a.return=t,a.sibling=null,e!==null&&(c=t.deletions,c===null?(t.deletions=[e],t.flags|=16):c.push(e)),t.child=a,t.memoizedState=null,a)}function Ei(e,t){return t=Ai({mode:"visible",children:t},e.mode),t.return=e,e.child=t}function Ai(e,t){return If(e,t,0,null)}function wi(e,t,a){return Va(t,e.child,null,a),e=Ei(t,t.pendingProps.children),e.flags|=2,t.memoizedState=null,e}function zf(e,t,a){e.lanes|=t;var n=e.alternate;n!==null&&(n.lanes|=t),Oi(e.return,t,a)}function Ni(e,t,a,n,l){var u=e.memoizedState;u===null?e.memoizedState={isBackwards:t,rendering:null,renderingStartTime:0,last:n,tail:a,tailMode:l}:(u.isBackwards=t,u.rendering=null,u.renderingStartTime=0,u.last=n,u.tail=a,u.tailMode=l)}function Rf(e,t,a){var n=t.pendingProps,l=n.revealOrder,u=n.tail;if(Fe(e,t,n.children,a),n=qe.current,(n&2)!==0)n=n&1|2,t.flags|=128;else{if(e!==null&&(e.flags&128)!==0)e:for(e=t.child;e!==null;){if(e.tag===13)e.memoizedState!==null&&zf(e,a,t);else if(e.tag===19)zf(e,a,t);else if(e.child!==null){e.child.return=e,e=e.child;continue}if(e===t)break e;for(;e.sibling===null;){if(e.return===null||e.return===t)break e;e=e.return}e.sibling.return=e.return,e=e.sibling}n&=1}switch(ve(qe,n),l){case"forwards":for(a=t.child,l=null;a!==null;)e=a.alternate,e!==null&&_u(e)===null&&(l=a),a=a.sibling;a=l,a===null?(l=t.child,t.child=null):(l=a.sibling,a.sibling=null),Ni(t,!1,l,a,u);break;case"backwards":for(a=null,l=t.child,t.child=null;l!==null;){if(e=l.alternate,e!==null&&_u(e)===null){t.child=l;break}e=l.sibling,l.sibling=a,a=l,l=e}Ni(t,!0,a,null,u);break;case"together":Ni(t,!1,null,null,void 0);break;default:t.memoizedState=null}return t.child}function Pt(e,t,a){if(e!==null&&(t.dependencies=e.dependencies),za|=t.lanes,(a&t.childLanes)===0)if(e!==null){if(Tl(e,t,a,!1),(a&t.childLanes)===0)return null}else return null;if(e!==null&&t.child!==e.child)throw Error(f(153));if(t.child!==null){for(e=t.child,a=Na(e,e.pendingProps),t.child=a,a.return=t;e.sibling!==null;)e=e.sibling,a=a.sibling=Na(e,e.pendingProps),a.return=t;a.sibling=null}return t.child}function zi(e,t){return(e.lanes&t)!==0?!0:(e=e.dependencies,!!(e!==null&&Ou(e)))}function Av(e,t,a){switch(t.tag){case 3:fa(t,t.stateNode.containerInfo),ya(t,Ye,e.memoizedState.cache),fl();break;case 27:case 5:cn(t);break;case 4:fa(t,t.stateNode.containerInfo);break;case 10:ya(t,t.type,t.memoizedProps.value);break;case 13:var n=t.memoizedState;if(n!==null)return n.dehydrated!==null?(pa(t),t.flags|=128,null):(a&t.child.childLanes)!==0?Nf(e,t,a):(pa(t),e=Pt(e,t,a),e!==null?e.sibling:null);pa(t);break;case 19:var l=(e.flags&128)!==0;if(n=(a&t.childLanes)!==0,n||(Tl(e,t,a,!1),n=(a&t.childLanes)!==0),l){if(n)return Rf(e,t,a);t.flags|=128}if(l=t.memoizedState,l!==null&&(l.rendering=null,l.tail=null,l.lastEffect=null),ve(qe,qe.current),n)break;return null;case 22:case 23:return t.lanes=0,xf(e,t,a);case 24:ya(t,Ye,e.memoizedState.cache)}return Pt(e,t,a)}function Of(e,t,a){if(e!==null)if(e.memoizedProps!==t.pendingProps)Ve=!0;else{if(!zi(e,a)&&(t.flags&128)===0)return Ve=!1,Av(e,t,a);Ve=(e.flags&131072)!==0}else Ve=!1,se&&(t.flags&1048576)!==0&&ho(t,hu,t.index);switch(t.lanes=0,t.tag){case 16:e:{e=t.pendingProps;var n=t.elementType,l=n._init;if(n=l(n._payload),t.type=n,typeof n=="function")Li(n)?(e=Fa(n,e),t.tag=1,t=Af(null,t,n,e,a)):(t.tag=0,t=yi(null,t,n,e,a));else{if(n!=null){if(l=n.$$typeof,l===he){t.tag=11,t=bf(null,t,n,e,a);break e}else if(l===Te){t.tag=14,t=yf(null,t,n,e,a);break e}}throw t=it(n)||n,Error(f(306,t,""))}}return t;case 0:return yi(e,t,t.type,t.pendingProps,a);case 1:return n=t.type,l=Fa(n,t.pendingProps),Af(e,t,n,l,a);case 3:e:{if(fa(t,t.stateNode.containerInfo),e===null)throw Error(f(387));var u=t.pendingProps;l=t.memoizedState,n=l.element,Di(e,t),wl(t,u,null,a);var c=t.memoizedState;if(u=c.cache,ya(t,Ye,u),u!==l.cache&&Mi(t,[Ye],a,!0),Al(),u=c.element,l.isDehydrated)if(l={element:u,isDehydrated:!1,cache:c.cache},t.updateQueue.baseState=l,t.memoizedState=l,t.flags&256){t=wf(e,t,u,a);break e}else if(u!==n){n=Tt(Error(f(424)),t),dl(n),t=wf(e,t,u,a);break e}else for(We=kt(t.stateNode.containerInfo.firstChild),ut=t,se=!0,Dt=null,Ht=!0,a=xo(t,null,u,a),t.child=a;a;)a.flags=a.flags&-3|4096,a=a.sibling;else{if(fl(),u===n){t=Pt(e,t,a);break e}Fe(e,t,u,a)}t=t.child}return t;case 26:return xl(e,t),e===null?(a=Dd(t.type,null,t.pendingProps,null))?t.memoizedState=a:se||(a=t.type,e=t.pendingProps,n=Vu(bt.current).createElement(a),n[nt]=t,n[rt]=e,Pe(n,a,e),Ze(n),t.stateNode=n):t.memoizedState=Dd(t.type,e.memoizedProps,t.pendingProps,e.memoizedState),null;case 27:return cn(t),e===null&&se&&(n=t.stateNode=Od(t.type,t.pendingProps,bt.current),ut=t,Ht=!0,We=kt(n.firstChild)),n=t.pendingProps.children,e!==null||se?Fe(e,t,n,a):t.child=Va(t,null,n,a),xl(e,t),t.child;case 5:return e===null&&se&&((l=n=We)&&(n=t0(n,t.type,t.pendingProps,Ht),n!==null?(t.stateNode=n,ut=t,We=kt(n.firstChild),Ht=!1,l=!0):l=!1),l||Za(t)),cn(t),l=t.type,u=t.pendingProps,c=e!==null?e.memoizedProps:null,n=u.children,mr(l,u)?n=null:c!==null&&mr(l,c)&&(t.flags|=32),t.memoizedState!==null&&(l=ai(e,t,_v,null,null,a),Gl._currentValue=l),xl(e,t),Fe(e,t,n,a),t.child;case 6:return e===null&&se&&((e=a=We)&&(a=a0(a,t.pendingProps,Ht),a!==null?(t.stateNode=a,ut=t,We=null,e=!0):e=!1),e||Za(t)),null;case 13:return Nf(e,t,a);case 4:return fa(t,t.stateNode.containerInfo),n=t.pendingProps,e===null?t.child=Va(t,null,n,a):Fe(e,t,n,a),t.child;case 11:return bf(e,t,t.type,t.pendingProps,a);case 7:return Fe(e,t,t.pendingProps,a),t.child;case 8:return Fe(e,t,t.pendingProps.children,a),t.child;case 12:return Fe(e,t,t.pendingProps.children,a),t.child;case 10:return n=t.pendingProps,ya(t,t.type,n.value),Fe(e,t,n.children,a),t.child;case 9:return l=t.type._context,n=t.pendingProps.children,Ia(t),l=lt(l),n=n(l),t.flags|=1,Fe(e,t,n,a),t.child;case 14:return yf(e,t,t.type,t.pendingProps,a);case 15:return Sf(e,t,t.type,t.pendingProps,a);case 19:return Rf(e,t,a);case 22:return xf(e,t,a);case 24:return Ia(t),n=lt(Ye),e===null?(l=ei(),l===null&&(l=ye,u=Pc(),l.pooledCache=u,u.refCount++,u!==null&&(l.pooledCacheLanes|=a),l=u),t.memoizedState={parent:n,cache:l},ji(t),ya(t,Ye,l)):((e.lanes&a)!==0&&(Di(e,t),wl(t,null,null,a),Al()),l=e.memoizedState,u=t.memoizedState,l.parent!==n?(l={parent:n,cache:n},t.memoizedState=l,t.lanes===0&&(t.memoizedState=t.updateQueue.baseState=l),ya(t,Ye,n)):(n=u.cache,ya(t,Ye,n),n!==l.cache&&Mi(t,[Ye],a,!0))),Fe(e,t,t.pendingProps.children,a),t.child;case 29:throw t.pendingProps}throw Error(f(156,t.tag))}var Ri=re(null),Pa=null,It=null;function ya(e,t,a){ve(Ri,t._currentValue),t._currentValue=a}function ea(e){e._currentValue=Ri.current,Ee(Ri)}function Oi(e,t,a){for(;e!==null;){var n=e.alternate;if((e.childLanes&t)!==t?(e.childLanes|=t,n!==null&&(n.childLanes|=t)):n!==null&&(n.childLanes&t)!==t&&(n.childLanes|=t),e===a)break;e=e.return}}function Mi(e,t,a,n){var l=e.child;for(l!==null&&(l.return=e);l!==null;){var u=l.dependencies;if(u!==null){var c=l.child;u=u.firstContext;e:for(;u!==null;){var r=u;u=l;for(var o=0;o<t.length;o++)if(r.context===t[o]){u.lanes|=a,r=u.alternate,r!==null&&(r.lanes|=a),Oi(u.return,a,e),n||(c=null);break e}u=r.next}}else if(l.tag===18){if(c=l.return,c===null)throw Error(f(341));c.lanes|=a,u=c.alternate,u!==null&&(u.lanes|=a),Oi(c,a,e),c=null}else c=l.child;if(c!==null)c.return=l;else for(c=l;c!==null;){if(c===e){c=null;break}if(l=c.sibling,l!==null){l.return=c.return,c=l;break}c=c.return}l=c}}function Tl(e,t,a,n){e=null;for(var l=t,u=!1;l!==null;){if(!u){if((l.flags&524288)!==0)u=!0;else if((l.flags&262144)!==0)break}if(l.tag===10){var c=l.alternate;if(c===null)throw Error(f(387));if(c=c.memoizedProps,c!==null){var r=l.type;mt(l.pendingProps.value,c.value)||(e!==null?e.push(r):e=[r])}}else if(l===ft.current){if(c=l.alternate,c===null)throw Error(f(387));c.memoizedState.memoizedState!==l.memoizedState.memoizedState&&(e!==null?e.push(Gl):e=[Gl])}l=l.return}e!==null&&Mi(t,e,a,n),t.flags|=262144}function Ou(e){for(e=e.firstContext;e!==null;){if(!mt(e.context._currentValue,e.memoizedValue))return!0;e=e.next}return!1}function Ia(e){Pa=e,It=null,e=e.dependencies,e!==null&&(e.firstContext=null)}function lt(e){return Mf(Pa,e)}function Mu(e,t){return Pa===null&&Ia(e),Mf(e,t)}function Mf(e,t){var a=t._currentValue;if(t={context:t,memoizedValue:a,next:null},It===null){if(e===null)throw Error(f(308));It=t,e.dependencies={lanes:0,firstContext:t},e.flags|=524288}else It=It.next=t;return a}var Sa=!1;function ji(e){e.updateQueue={baseState:e.memoizedState,firstBaseUpdate:null,lastBaseUpdate:null,shared:{pending:null,lanes:0,hiddenCallbacks:null},callbacks:null}}function Di(e,t){e=e.updateQueue,t.updateQueue===e&&(t.updateQueue={baseState:e.baseState,firstBaseUpdate:e.firstBaseUpdate,lastBaseUpdate:e.lastBaseUpdate,shared:e.shared,callbacks:null})}function xa(e){return{lane:e,tag:0,payload:null,callback:null,next:null}}function Ta(e,t,a){var n=e.updateQueue;if(n===null)return null;if(n=n.shared,(we&2)!==0){var l=n.pending;return l===null?t.next=t:(t.next=l.next,l.next=t),n.pending=t,t=fu(e),oo(e,null,a),t}return ou(e,n,t,a),fu(e)}function El(e,t,a){if(t=t.updateQueue,t!==null&&(t=t.shared,(a&4194176)!==0)){var n=t.lanes;n&=e.pendingLanes,a|=n,t.lanes=a,_s(e,a)}}function Ui(e,t){var a=e.updateQueue,n=e.alternate;if(n!==null&&(n=n.updateQueue,a===n)){var l=null,u=null;if(a=a.firstBaseUpdate,a!==null){do{var c={lane:a.lane,tag:a.tag,payload:a.payload,callback:null,next:null};u===null?l=u=c:u=u.next=c,a=a.next}while(a!==null);u===null?l=u=t:u=u.next=t}else l=u=t;a={baseState:n.baseState,firstBaseUpdate:l,lastBaseUpdate:u,shared:n.shared,callbacks:n.callbacks},e.updateQueue=a;return}e=a.lastBaseUpdate,e===null?a.firstBaseUpdate=t:e.next=t,a.lastBaseUpdate=t}var ki=!1;function Al(){if(ki){var e=Nn;if(e!==null)throw e}}function wl(e,t,a,n){ki=!1;var l=e.updateQueue;Sa=!1;var u=l.firstBaseUpdate,c=l.lastBaseUpdate,r=l.shared.pending;if(r!==null){l.shared.pending=null;var o=r,m=o.next;o.next=null,c===null?u=m:c.next=m,c=o;var x=e.alternate;x!==null&&(x=x.updateQueue,r=x.lastBaseUpdate,r!==c&&(r===null?x.firstBaseUpdate=m:r.next=m,x.lastBaseUpdate=o))}if(u!==null){var w=l.baseState;c=0,x=m=o=null,r=u;do{var _=r.lane&-536870913,S=_!==r.lane;if(S?(ie&_)===_:(n&_)===_){_!==0&&_===wn&&(ki=!0),x!==null&&(x=x.next={lane:0,tag:r.tag,payload:r.payload,callback:null,next:null});e:{var k=e,V=r;_=t;var Oe=a;switch(V.tag){case 1:if(k=V.payload,typeof k=="function"){w=k.call(Oe,w,_);break e}w=k;break e;case 3:k.flags=k.flags&-65537|128;case 0:if(k=V.payload,_=typeof k=="function"?k.call(Oe,w,_):k,_==null)break e;w=P({},w,_);break e;case 2:Sa=!0}}_=r.callback,_!==null&&(e.flags|=64,S&&(e.flags|=8192),S=l.callbacks,S===null?l.callbacks=[_]:S.push(_))}else S={lane:_,tag:r.tag,payload:r.payload,callback:r.callback,next:null},x===null?(m=x=S,o=w):x=x.next=S,c|=_;if(r=r.next,r===null){if(r=l.shared.pending,r===null)break;S=r,r=S.next,S.next=null,l.lastBaseUpdate=S,l.shared.pending=null}}while(!0);x===null&&(o=w),l.baseState=o,l.firstBaseUpdate=m,l.lastBaseUpdate=x,u===null&&(l.shared.lanes=0),za|=c,e.lanes=c,e.memoizedState=w}}function jf(e,t){if(typeof e!="function")throw Error(f(191,e));e.call(t)}function Df(e,t){var a=e.callbacks;if(a!==null)for(e.callbacks=null,e=0;e<a.length;e++)jf(a[e],t)}function Nl(e,t){try{var a=t.updateQueue,n=a!==null?a.lastEffect:null;if(n!==null){var l=n.next;a=l;do{if((a.tag&e)===e){n=void 0;var u=a.create,c=a.inst;n=u(),c.destroy=n}a=a.next}while(a!==l)}}catch(r){be(t,t.return,r)}}function Ea(e,t,a){try{var n=t.updateQueue,l=n!==null?n.lastEffect:null;if(l!==null){var u=l.next;n=u;do{if((n.tag&e)===e){var c=n.inst,r=c.destroy;if(r!==void 0){c.destroy=void 0,l=t;var o=a;try{r()}catch(m){be(l,o,m)}}}n=n.next}while(n!==u)}}catch(m){be(t,t.return,m)}}function Uf(e){var t=e.updateQueue;if(t!==null){var a=e.stateNode;try{Df(t,a)}catch(n){be(e,e.return,n)}}}function kf(e,t,a){a.props=Fa(e.type,e.memoizedProps),a.state=e.memoizedState;try{a.componentWillUnmount()}catch(n){be(e,t,n)}}function en(e,t){try{var a=e.ref;if(a!==null){var n=e.stateNode;switch(e.tag){case 26:case 27:case 5:var l=n;break;default:l=n}typeof a=="function"?e.refCleanup=a(l):a.current=l}}catch(u){be(e,t,u)}}function vt(e,t){var a=e.ref,n=e.refCleanup;if(a!==null)if(typeof n=="function")try{n()}catch(l){be(e,t,l)}finally{e.refCleanup=null,e=e.alternate,e!=null&&(e.refCleanup=null)}else if(typeof a=="function")try{a(null)}catch(l){be(e,t,l)}else a.current=null}function Cf(e){var t=e.type,a=e.memoizedProps,n=e.stateNode;try{e:switch(t){case"button":case"input":case"select":case"textarea":a.autoFocus&&n.focus();break e;case"img":a.src?n.src=a.src:a.srcSet&&(n.srcset=a.srcSet)}}catch(l){be(e,e.return,l)}}function Hf(e,t,a){try{var n=e.stateNode;Wv(n,e.type,a,t),n[rt]=t}catch(l){be(e,e.return,l)}}function Bf(e){return e.tag===5||e.tag===3||e.tag===26||e.tag===27||e.tag===4}function Ci(e){e:for(;;){for(;e.sibling===null;){if(e.return===null||Bf(e.return))return null;e=e.return}for(e.sibling.return=e.return,e=e.sibling;e.tag!==5&&e.tag!==6&&e.tag!==27&&e.tag!==18;){if(e.flags&2||e.child===null||e.tag===4)continue e;e.child.return=e,e=e.child}if(!(e.flags&2))return e.stateNode}}function Hi(e,t,a){var n=e.tag;if(n===5||n===6)e=e.stateNode,t?a.nodeType===8?a.parentNode.insertBefore(e,t):a.insertBefore(e,t):(a.nodeType===8?(t=a.parentNode,t.insertBefore(e,a)):(t=a,t.appendChild(e)),a=a._reactRootContainer,a!=null||t.onclick!==null||(t.onclick=Zu));else if(n!==4&&n!==27&&(e=e.child,e!==null))for(Hi(e,t,a),e=e.sibling;e!==null;)Hi(e,t,a),e=e.sibling}function ju(e,t,a){var n=e.tag;if(n===5||n===6)e=e.stateNode,t?a.insertBefore(e,t):a.appendChild(e);else if(n!==4&&n!==27&&(e=e.child,e!==null))for(ju(e,t,a),e=e.sibling;e!==null;)ju(e,t,a),e=e.sibling}var ta=!1,ze=!1,Bi=!1,qf=typeof WeakSet=="function"?WeakSet:Set,Ke=null,Yf=!1;function wv(e,t){if(e=e.containerInfo,dr=Pu,e=to(e),Yc(e)){if("selectionStart"in e)var a={start:e.selectionStart,end:e.selectionEnd};else e:{a=(a=e.ownerDocument)&&a.defaultView||window;var n=a.getSelection&&a.getSelection();if(n&&n.rangeCount!==0){a=n.anchorNode;var l=n.anchorOffset,u=n.focusNode;n=n.focusOffset;try{a.nodeType,u.nodeType}catch{a=null;break e}var c=0,r=-1,o=-1,m=0,x=0,w=e,_=null;t:for(;;){for(var S;w!==a||l!==0&&w.nodeType!==3||(r=c+l),w!==u||n!==0&&w.nodeType!==3||(o=c+n),w.nodeType===3&&(c+=w.nodeValue.length),(S=w.firstChild)!==null;)_=w,w=S;for(;;){if(w===e)break t;if(_===a&&++m===l&&(r=c),_===u&&++x===n&&(o=c),(S=w.nextSibling)!==null)break;w=_,_=w.parentNode}w=S}a=r===-1||o===-1?null:{start:r,end:o}}else a=null}a=a||{start:0,end:0}}else a=null;for(hr={focusedElem:e,selectionRange:a},Pu=!1,Ke=t;Ke!==null;)if(t=Ke,e=t.child,(t.subtreeFlags&1028)!==0&&e!==null)e.return=t,Ke=e;else for(;Ke!==null;){switch(t=Ke,u=t.alternate,e=t.flags,t.tag){case 0:break;case 11:case 15:break;case 1:if((e&1024)!==0&&u!==null){e=void 0,a=t,l=u.memoizedProps,u=u.memoizedState,n=a.stateNode;try{var k=Fa(a.type,l,a.elementType===a.type);e=n.getSnapshotBeforeUpdate(k,u),n.__reactInternalSnapshotBeforeUpdate=e}catch(V){be(a,a.return,V)}}break;case 3:if((e&1024)!==0){if(e=t.stateNode.containerInfo,a=e.nodeType,a===9)gr(e);else if(a===1)switch(e.nodeName){case"HEAD":case"HTML":case"BODY":gr(e);break;default:e.textContent=""}}break;case 5:case 26:case 27:case 6:case 4:case 17:break;default:if((e&1024)!==0)throw Error(f(163))}if(e=t.sibling,e!==null){e.return=t.return,Ke=e;break}Ke=t.return}return k=Yf,Yf=!1,k}function Gf(e,t,a){var n=a.flags;switch(a.tag){case 0:case 11:case 15:na(e,a),n&4&&Nl(5,a);break;case 1:if(na(e,a),n&4)if(e=a.stateNode,t===null)try{e.componentDidMount()}catch(r){be(a,a.return,r)}else{var l=Fa(a.type,t.memoizedProps);t=t.memoizedState;try{e.componentDidUpdate(l,t,e.__reactInternalSnapshotBeforeUpdate)}catch(r){be(a,a.return,r)}}n&64&&Uf(a),n&512&&en(a,a.return);break;case 3:if(na(e,a),n&64&&(n=a.updateQueue,n!==null)){if(e=null,a.child!==null)switch(a.child.tag){case 27:case 5:e=a.child.stateNode;break;case 1:e=a.child.stateNode}try{Df(n,e)}catch(r){be(a,a.return,r)}}break;case 26:na(e,a),n&512&&en(a,a.return);break;case 27:case 5:na(e,a),t===null&&n&4&&Cf(a),n&512&&en(a,a.return);break;case 12:na(e,a);break;case 13:na(e,a),n&4&&Qf(e,a);break;case 22:if(l=a.memoizedState!==null||ta,!l){t=t!==null&&t.memoizedState!==null||ze;var u=ta,c=ze;ta=l,(ze=t)&&!c?Aa(e,a,(a.subtreeFlags&8772)!==0):na(e,a),ta=u,ze=c}n&512&&(a.memoizedProps.mode==="manual"?en(a,a.return):vt(a,a.return));break;default:na(e,a)}}function Lf(e){var t=e.alternate;t!==null&&(e.alternate=null,Lf(t)),e.child=null,e.deletions=null,e.sibling=null,e.tag===5&&(t=e.stateNode,t!==null&&Ec(t)),e.stateNode=null,e.return=null,e.dependencies=null,e.memoizedProps=null,e.memoizedState=null,e.pendingProps=null,e.stateNode=null,e.updateQueue=null}var Ce=null,pt=!1;function aa(e,t,a){for(a=a.child;a!==null;)Xf(e,t,a),a=a.sibling}function Xf(e,t,a){if(dt&&typeof dt.onCommitFiberUnmount=="function")try{dt.onCommitFiberUnmount(Wn,a)}catch{}switch(a.tag){case 26:ze||vt(a,t),aa(e,t,a),a.memoizedState?a.memoizedState.count--:a.stateNode&&(a=a.stateNode,a.parentNode.removeChild(a));break;case 27:ze||vt(a,t);var n=Ce,l=pt;for(Ce=a.stateNode,aa(e,t,a),a=a.stateNode,t=a.attributes;t.length;)a.removeAttributeNode(t[0]);Ec(a),Ce=n,pt=l;break;case 5:ze||vt(a,t);case 6:l=Ce;var u=pt;if(Ce=null,aa(e,t,a),Ce=l,pt=u,Ce!==null)if(pt)try{e=Ce,n=a.stateNode,e.nodeType===8?e.parentNode.removeChild(n):e.removeChild(n)}catch(c){be(a,t,c)}else try{Ce.removeChild(a.stateNode)}catch(c){be(a,t,c)}break;case 18:Ce!==null&&(pt?(t=Ce,a=a.stateNode,t.nodeType===8?pr(t.parentNode,a):t.nodeType===1&&pr(t,a),Zl(t)):pr(Ce,a.stateNode));break;case 4:n=Ce,l=pt,Ce=a.stateNode.containerInfo,pt=!0,aa(e,t,a),Ce=n,pt=l;break;case 0:case 11:case 14:case 15:ze||Ea(2,a,t),ze||Ea(4,a,t),aa(e,t,a);break;case 1:ze||(vt(a,t),n=a.stateNode,typeof n.componentWillUnmount=="function"&&kf(a,t,n)),aa(e,t,a);break;case 21:aa(e,t,a);break;case 22:ze||vt(a,t),ze=(n=ze)||a.memoizedState!==null,aa(e,t,a),ze=n;break;default:aa(e,t,a)}}function Qf(e,t){if(t.memoizedState===null&&(e=t.alternate,e!==null&&(e=e.memoizedState,e!==null&&(e=e.dehydrated,e!==null))))try{Zl(e)}catch(a){be(t,t.return,a)}}function Nv(e){switch(e.tag){case 13:case 19:var t=e.stateNode;return t===null&&(t=e.stateNode=new qf),t;case 22:return e=e.stateNode,t=e._retryCache,t===null&&(t=e._retryCache=new qf),t;default:throw Error(f(435,e.tag))}}function qi(e,t){var a=Nv(e);t.forEach(function(n){var l=Yv.bind(null,e,n);a.has(n)||(a.add(n),n.then(l,l))})}function Nt(e,t){var a=t.deletions;if(a!==null)for(var n=0;n<a.length;n++){var l=a[n],u=e,c=t,r=c;e:for(;r!==null;){switch(r.tag){case 27:case 5:Ce=r.stateNode,pt=!1;break e;case 3:Ce=r.stateNode.containerInfo,pt=!0;break e;case 4:Ce=r.stateNode.containerInfo,pt=!0;break e}r=r.return}if(Ce===null)throw Error(f(160));Xf(u,c,l),Ce=null,pt=!1,u=l.alternate,u!==null&&(u.return=null),l.return=null}if(t.subtreeFlags&13878)for(t=t.child;t!==null;)Zf(t,e),t=t.sibling}var Ut=null;function Zf(e,t){var a=e.alternate,n=e.flags;switch(e.tag){case 0:case 11:case 14:case 15:Nt(t,e),zt(e),n&4&&(Ea(3,e,e.return),Nl(3,e),Ea(5,e,e.return));break;case 1:Nt(t,e),zt(e),n&512&&(ze||a===null||vt(a,a.return)),n&64&&ta&&(e=e.updateQueue,e!==null&&(n=e.callbacks,n!==null&&(a=e.shared.hiddenCallbacks,e.shared.hiddenCallbacks=a===null?n:a.concat(n))));break;case 26:var l=Ut;if(Nt(t,e),zt(e),n&512&&(ze||a===null||vt(a,a.return)),n&4){var u=a!==null?a.memoizedState:null;if(n=e.memoizedState,a===null)if(n===null)if(e.stateNode===null){e:{n=e.type,a=e.memoizedProps,l=l.ownerDocument||l;t:switch(n){case"title":u=l.getElementsByTagName("title")[0],(!u||u[In]||u[nt]||u.namespaceURI==="http://www.w3.org/2000/svg"||u.hasAttribute("itemprop"))&&(u=l.createElement(n),l.head.insertBefore(u,l.querySelector("head > title"))),Pe(u,n,a),u[nt]=e,Ze(u),n=u;break e;case"link":var c=Cd("link","href",l).get(n+(a.href||""));if(c){for(var r=0;r<c.length;r++)if(u=c[r],u.getAttribute("href")===(a.href==null?null:a.href)&&u.getAttribute("rel")===(a.rel==null?null:a.rel)&&u.getAttribute("title")===(a.title==null?null:a.title)&&u.getAttribute("crossorigin")===(a.crossOrigin==null?null:a.crossOrigin)){c.splice(r,1);break t}}u=l.createElement(n),Pe(u,n,a),l.head.appendChild(u);break;case"meta":if(c=Cd("meta","content",l).get(n+(a.content||""))){for(r=0;r<c.length;r++)if(u=c[r],u.getAttribute("content")===(a.content==null?null:""+a.content)&&u.getAttribute("name")===(a.name==null?null:a.name)&&u.getAttribute("property")===(a.property==null?null:a.property)&&u.getAttribute("http-equiv")===(a.httpEquiv==null?null:a.httpEquiv)&&u.getAttribute("charset")===(a.charSet==null?null:a.charSet)){c.splice(r,1);break t}}u=l.createElement(n),Pe(u,n,a),l.head.appendChild(u);break;default:throw Error(f(468,n))}u[nt]=e,Ze(u),n=u}e.stateNode=n}else Hd(l,e.type,e.stateNode);else e.stateNode=kd(l,n,e.memoizedProps);else u!==n?(u===null?a.stateNode!==null&&(a=a.stateNode,a.parentNode.removeChild(a)):u.count--,n===null?Hd(l,e.type,e.stateNode):kd(l,n,e.memoizedProps)):n===null&&e.stateNode!==null&&Hf(e,e.memoizedProps,a.memoizedProps)}break;case 27:if(n&4&&e.alternate===null){l=e.stateNode,u=e.memoizedProps;try{for(var o=l.firstChild;o;){var m=o.nextSibling,x=o.nodeName;o[In]||x==="HEAD"||x==="BODY"||x==="SCRIPT"||x==="STYLE"||x==="LINK"&&o.rel.toLowerCase()==="stylesheet"||l.removeChild(o),o=m}for(var w=e.type,_=l.attributes;_.length;)l.removeAttributeNode(_[0]);Pe(l,w,u),l[nt]=e,l[rt]=u}catch(k){be(e,e.return,k)}}case 5:if(Nt(t,e),zt(e),n&512&&(ze||a===null||vt(a,a.return)),e.flags&32){l=e.stateNode;try{mn(l,"")}catch(k){be(e,e.return,k)}}n&4&&e.stateNode!=null&&(l=e.memoizedProps,Hf(e,l,a!==null?a.memoizedProps:l)),n&1024&&(Bi=!0);break;case 6:if(Nt(t,e),zt(e),n&4){if(e.stateNode===null)throw Error(f(162));n=e.memoizedProps,a=e.stateNode;try{a.nodeValue=n}catch(k){be(e,e.return,k)}}break;case 3:if($u=null,l=Ut,Ut=Ku(t.containerInfo),Nt(t,e),Ut=l,zt(e),n&4&&a!==null&&a.memoizedState.isDehydrated)try{Zl(t.containerInfo)}catch(k){be(e,e.return,k)}Bi&&(Bi=!1,Vf(e));break;case 4:n=Ut,Ut=Ku(e.stateNode.containerInfo),Nt(t,e),zt(e),Ut=n;break;case 12:Nt(t,e),zt(e);break;case 13:Nt(t,e),zt(e),e.child.flags&8192&&e.memoizedState!==null!=(a!==null&&a.memoizedState!==null)&&(Ji=E()),n&4&&(n=e.updateQueue,n!==null&&(e.updateQueue=null,qi(e,n)));break;case 22:if(n&512&&(ze||a===null||vt(a,a.return)),o=e.memoizedState!==null,m=a!==null&&a.memoizedState!==null,x=ta,w=ze,ta=x||o,ze=w||m,Nt(t,e),ze=w,ta=x,zt(e),t=e.stateNode,t._current=e,t._visibility&=-3,t._visibility|=t._pendingVisibility&2,n&8192&&(t._visibility=o?t._visibility&-2:t._visibility|1,o&&(t=ta||ze,a===null||m||t||Mn(e)),e.memoizedProps===null||e.memoizedProps.mode!=="manual"))e:for(a=null,t=e;;){if(t.tag===5||t.tag===26||t.tag===27){if(a===null){m=a=t;try{if(l=m.stateNode,o)u=l.style,typeof u.setProperty=="function"?u.setProperty("display","none","important"):u.display="none";else{c=m.stateNode,r=m.memoizedProps.style;var S=r!=null&&r.hasOwnProperty("display")?r.display:null;c.style.display=S==null||typeof S=="boolean"?"":(""+S).trim()}}catch(k){be(m,m.return,k)}}}else if(t.tag===6){if(a===null){m=t;try{m.stateNode.nodeValue=o?"":m.memoizedProps}catch(k){be(m,m.return,k)}}}else if((t.tag!==22&&t.tag!==23||t.memoizedState===null||t===e)&&t.child!==null){t.child.return=t,t=t.child;continue}if(t===e)break e;for(;t.sibling===null;){if(t.return===null||t.return===e)break e;a===t&&(a=null),t=t.return}a===t&&(a=null),t.sibling.return=t.return,t=t.sibling}n&4&&(n=e.updateQueue,n!==null&&(a=n.retryQueue,a!==null&&(n.retryQueue=null,qi(e,a))));break;case 19:Nt(t,e),zt(e),n&4&&(n=e.updateQueue,n!==null&&(e.updateQueue=null,qi(e,n)));break;case 21:break;default:Nt(t,e),zt(e)}}function zt(e){var t=e.flags;if(t&2){try{if(e.tag!==27){e:{for(var a=e.return;a!==null;){if(Bf(a)){var n=a;break e}a=a.return}throw Error(f(160))}switch(n.tag){case 27:var l=n.stateNode,u=Ci(e);ju(e,u,l);break;case 5:var c=n.stateNode;n.flags&32&&(mn(c,""),n.flags&=-33);var r=Ci(e);ju(e,r,c);break;case 3:case 4:var o=n.stateNode.containerInfo,m=Ci(e);Hi(e,m,o);break;default:throw Error(f(161))}}}catch(x){be(e,e.return,x)}e.flags&=-3}t&4096&&(e.flags&=-4097)}function Vf(e){if(e.subtreeFlags&1024)for(e=e.child;e!==null;){var t=e;Vf(t),t.tag===5&&t.flags&1024&&t.stateNode.reset(),e=e.sibling}}function na(e,t){if(t.subtreeFlags&8772)for(t=t.child;t!==null;)Gf(e,t.alternate,t),t=t.sibling}function Mn(e){for(e=e.child;e!==null;){var t=e;switch(t.tag){case 0:case 11:case 14:case 15:Ea(4,t,t.return),Mn(t);break;case 1:vt(t,t.return);var a=t.stateNode;typeof a.componentWillUnmount=="function"&&kf(t,t.return,a),Mn(t);break;case 26:case 27:case 5:vt(t,t.return),Mn(t);break;case 22:vt(t,t.return),t.memoizedState===null&&Mn(t);break;default:Mn(t)}e=e.sibling}}function Aa(e,t,a){for(a=a&&(t.subtreeFlags&8772)!==0,t=t.child;t!==null;){var n=t.alternate,l=e,u=t,c=u.flags;switch(u.tag){case 0:case 11:case 15:Aa(l,u,a),Nl(4,u);break;case 1:if(Aa(l,u,a),n=u,l=n.stateNode,typeof l.componentDidMount=="function")try{l.componentDidMount()}catch(m){be(n,n.return,m)}if(n=u,l=n.updateQueue,l!==null){var r=n.stateNode;try{var o=l.shared.hiddenCallbacks;if(o!==null)for(l.shared.hiddenCallbacks=null,l=0;l<o.length;l++)jf(o[l],r)}catch(m){be(n,n.return,m)}}a&&c&64&&Uf(u),en(u,u.return);break;case 26:case 27:case 5:Aa(l,u,a),a&&n===null&&c&4&&Cf(u),en(u,u.return);break;case 12:Aa(l,u,a);break;case 13:Aa(l,u,a),a&&c&4&&Qf(l,u);break;case 22:u.memoizedState===null&&Aa(l,u,a),en(u,u.return);break;default:Aa(l,u,a)}t=t.sibling}}function Yi(e,t){var a=null;e!==null&&e.memoizedState!==null&&e.memoizedState.cachePool!==null&&(a=e.memoizedState.cachePool.pool),e=null,t.memoizedState!==null&&t.memoizedState.cachePool!==null&&(e=t.memoizedState.cachePool.pool),e!==a&&(e!=null&&e.refCount++,a!=null&&gl(a))}function Gi(e,t){e=null,t.alternate!==null&&(e=t.alternate.memoizedState.cache),t=t.memoizedState.cache,t!==e&&(t.refCount++,e!=null&&gl(e))}function wa(e,t,a,n){if(t.subtreeFlags&10256)for(t=t.child;t!==null;)Kf(e,t,a,n),t=t.sibling}function Kf(e,t,a,n){var l=t.flags;switch(t.tag){case 0:case 11:case 15:wa(e,t,a,n),l&2048&&Nl(9,t);break;case 3:wa(e,t,a,n),l&2048&&(e=null,t.alternate!==null&&(e=t.alternate.memoizedState.cache),t=t.memoizedState.cache,t!==e&&(t.refCount++,e!=null&&gl(e)));break;case 12:if(l&2048){wa(e,t,a,n),e=t.stateNode;try{var u=t.memoizedProps,c=u.id,r=u.onPostCommit;typeof r=="function"&&r(c,t.alternate===null?"mount":"update",e.passiveEffectDuration,-0)}catch(o){be(t,t.return,o)}}else wa(e,t,a,n);break;case 23:break;case 22:u=t.stateNode,t.memoizedState!==null?u._visibility&4?wa(e,t,a,n):zl(e,t):u._visibility&4?wa(e,t,a,n):(u._visibility|=4,jn(e,t,a,n,(t.subtreeFlags&10256)!==0)),l&2048&&Yi(t.alternate,t);break;case 24:wa(e,t,a,n),l&2048&&Gi(t.alternate,t);break;default:wa(e,t,a,n)}}function jn(e,t,a,n,l){for(l=l&&(t.subtreeFlags&10256)!==0,t=t.child;t!==null;){var u=e,c=t,r=a,o=n,m=c.flags;switch(c.tag){case 0:case 11:case 15:jn(u,c,r,o,l),Nl(8,c);break;case 23:break;case 22:var x=c.stateNode;c.memoizedState!==null?x._visibility&4?jn(u,c,r,o,l):zl(u,c):(x._visibility|=4,jn(u,c,r,o,l)),l&&m&2048&&Yi(c.alternate,c);break;case 24:jn(u,c,r,o,l),l&&m&2048&&Gi(c.alternate,c);break;default:jn(u,c,r,o,l)}t=t.sibling}}function zl(e,t){if(t.subtreeFlags&10256)for(t=t.child;t!==null;){var a=e,n=t,l=n.flags;switch(n.tag){case 22:zl(a,n),l&2048&&Yi(n.alternate,n);break;case 24:zl(a,n),l&2048&&Gi(n.alternate,n);break;default:zl(a,n)}t=t.sibling}}var Rl=8192;function Dn(e){if(e.subtreeFlags&Rl)for(e=e.child;e!==null;)Jf(e),e=e.sibling}function Jf(e){switch(e.tag){case 26:Dn(e),e.flags&Rl&&e.memoizedState!==null&&v0(Ut,e.memoizedState,e.memoizedProps);break;case 5:Dn(e);break;case 3:case 4:var t=Ut;Ut=Ku(e.stateNode.containerInfo),Dn(e),Ut=t;break;case 22:e.memoizedState===null&&(t=e.alternate,t!==null&&t.memoizedState!==null?(t=Rl,Rl=16777216,Dn(e),Rl=t):Dn(e));break;default:Dn(e)}}function $f(e){var t=e.alternate;if(t!==null&&(e=t.child,e!==null)){t.child=null;do t=e.sibling,e.sibling=null,e=t;while(e!==null)}}function Ol(e){var t=e.deletions;if((e.flags&16)!==0){if(t!==null)for(var a=0;a<t.length;a++){var n=t[a];Ke=n,Ff(n,e)}$f(e)}if(e.subtreeFlags&10256)for(e=e.child;e!==null;)Wf(e),e=e.sibling}function Wf(e){switch(e.tag){case 0:case 11:case 15:Ol(e),e.flags&2048&&Ea(9,e,e.return);break;case 3:Ol(e);break;case 12:Ol(e);break;case 22:var t=e.stateNode;e.memoizedState!==null&&t._visibility&4&&(e.return===null||e.return.tag!==13)?(t._visibility&=-5,Du(e)):Ol(e);break;default:Ol(e)}}function Du(e){var t=e.deletions;if((e.flags&16)!==0){if(t!==null)for(var a=0;a<t.length;a++){var n=t[a];Ke=n,Ff(n,e)}$f(e)}for(e=e.child;e!==null;){switch(t=e,t.tag){case 0:case 11:case 15:Ea(8,t,t.return),Du(t);break;case 22:a=t.stateNode,a._visibility&4&&(a._visibility&=-5,Du(t));break;default:Du(t)}e=e.sibling}}function Ff(e,t){for(;Ke!==null;){var a=Ke;switch(a.tag){case 0:case 11:case 15:Ea(8,a,t);break;case 23:case 22:if(a.memoizedState!==null&&a.memoizedState.cachePool!==null){var n=a.memoizedState.cachePool.pool;n!=null&&n.refCount++}break;case 24:gl(a.memoizedState.cache)}if(n=a.child,n!==null)n.return=a,Ke=n;else e:for(a=e;Ke!==null;){n=Ke;var l=n.sibling,u=n.return;if(Lf(n),n===a){Ke=null;break e}if(l!==null){l.return=u,Ke=l;break e}Ke=u}}}function zv(e,t,a,n){this.tag=e,this.key=a,this.sibling=this.child=this.return=this.stateNode=this.type=this.elementType=null,this.index=0,this.refCleanup=this.ref=null,this.pendingProps=t,this.dependencies=this.memoizedState=this.updateQueue=this.memoizedProps=null,this.mode=n,this.subtreeFlags=this.flags=0,this.deletions=null,this.childLanes=this.lanes=0,this.alternate=null}function Rt(e,t,a,n){return new zv(e,t,a,n)}function Li(e){return e=e.prototype,!(!e||!e.isReactComponent)}function Na(e,t){var a=e.alternate;return a===null?(a=Rt(e.tag,t,e.key,e.mode),a.elementType=e.elementType,a.type=e.type,a.stateNode=e.stateNode,a.alternate=e,e.alternate=a):(a.pendingProps=t,a.type=e.type,a.flags=0,a.subtreeFlags=0,a.deletions=null),a.flags=e.flags&31457280,a.childLanes=e.childLanes,a.lanes=e.lanes,a.child=e.child,a.memoizedProps=e.memoizedProps,a.memoizedState=e.memoizedState,a.updateQueue=e.updateQueue,t=e.dependencies,a.dependencies=t===null?null:{lanes:t.lanes,firstContext:t.firstContext},a.sibling=e.sibling,a.index=e.index,a.ref=e.ref,a.refCleanup=e.refCleanup,a}function Pf(e,t){e.flags&=31457282;var a=e.alternate;return a===null?(e.childLanes=0,e.lanes=t,e.child=null,e.subtreeFlags=0,e.memoizedProps=null,e.memoizedState=null,e.updateQueue=null,e.dependencies=null,e.stateNode=null):(e.childLanes=a.childLanes,e.lanes=a.lanes,e.child=a.child,e.subtreeFlags=0,e.deletions=null,e.memoizedProps=a.memoizedProps,e.memoizedState=a.memoizedState,e.updateQueue=a.updateQueue,e.type=a.type,t=a.dependencies,e.dependencies=t===null?null:{lanes:t.lanes,firstContext:t.firstContext}),e}function Uu(e,t,a,n,l,u){var c=0;if(n=e,typeof e=="function")Li(e)&&(c=1);else if(typeof e=="string")c=h0(e,a,$e.current)?26:e==="html"||e==="head"||e==="body"?27:5;else e:switch(e){case R:return tn(a.children,l,u,t);case y:c=8,l|=24;break;case Z:return e=Rt(12,a,t,l|2),e.elementType=Z,e.lanes=u,e;case ce:return e=Rt(13,a,t,l),e.elementType=ce,e.lanes=u,e;case me:return e=Rt(19,a,t,l),e.elementType=me,e.lanes=u,e;case Me:return If(a,l,u,t);default:if(typeof e=="object"&&e!==null)switch(e.$$typeof){case J:case ue:c=10;break e;case ae:c=9;break e;case he:c=11;break e;case Te:c=14;break e;case fe:c=16,n=null;break e}c=29,a=Error(f(130,e===null?"null":typeof e,"")),n=null}return t=Rt(c,a,t,l),t.elementType=e,t.type=n,t.lanes=u,t}function tn(e,t,a,n){return e=Rt(7,e,n,t),e.lanes=a,e}function If(e,t,a,n){e=Rt(22,e,n,t),e.elementType=Me,e.lanes=a;var l={_visibility:1,_pendingVisibility:1,_pendingMarkers:null,_retryCache:null,_transitions:null,_current:null,detach:function(){var u=l._current;if(u===null)throw Error(f(456));if((l._pendingVisibility&2)===0){var c=va(u,2);c!==null&&(l._pendingVisibility|=2,ct(c,u,2))}},attach:function(){var u=l._current;if(u===null)throw Error(f(456));if((l._pendingVisibility&2)!==0){var c=va(u,2);c!==null&&(l._pendingVisibility&=-3,ct(c,u,2))}}};return e.stateNode=l,e}function Xi(e,t,a){return e=Rt(6,e,null,t),e.lanes=a,e}function Qi(e,t,a){return t=Rt(4,e.children!==null?e.children:[],e.key,t),t.lanes=a,t.stateNode={containerInfo:e.containerInfo,pendingChildren:null,implementation:e.implementation},t}function la(e){e.flags|=4}function ed(e,t){if(t.type!=="stylesheet"||(t.state.loading&4)!==0)e.flags&=-16777217;else if(e.flags|=16777216,!Bd(t)){if(t=wt.current,t!==null&&((ie&4194176)===ie?Bt!==null:(ie&62914560)!==ie&&(ie&536870912)===0||t!==Bt))throw ml=$c,po;e.flags|=8192}}function ku(e,t){t!==null&&(e.flags|=4),e.flags&16384&&(t=e.tag!==22?ps():536870912,e.lanes|=t,kn|=t)}function Ml(e,t){if(!se)switch(e.tailMode){case"hidden":t=e.tail;for(var a=null;t!==null;)t.alternate!==null&&(a=t),t=t.sibling;a===null?e.tail=null:a.sibling=null;break;case"collapsed":a=e.tail;for(var n=null;a!==null;)a.alternate!==null&&(n=a),a=a.sibling;n===null?t||e.tail===null?e.tail=null:e.tail.sibling=null:n.sibling=null}}function Ae(e){var t=e.alternate!==null&&e.alternate.child===e.child,a=0,n=0;if(t)for(var l=e.child;l!==null;)a|=l.lanes|l.childLanes,n|=l.subtreeFlags&31457280,n|=l.flags&31457280,l.return=e,l=l.sibling;else for(l=e.child;l!==null;)a|=l.lanes|l.childLanes,n|=l.subtreeFlags,n|=l.flags,l.return=e,l=l.sibling;return e.subtreeFlags|=n,e.childLanes=a,t}function Rv(e,t,a){var n=t.pendingProps;switch(Kc(t),t.tag){case 16:case 15:case 0:case 11:case 7:case 8:case 12:case 9:case 14:return Ae(t),null;case 1:return Ae(t),null;case 3:return a=t.stateNode,n=null,e!==null&&(n=e.memoizedState.cache),t.memoizedState.cache!==n&&(t.flags|=2048),ea(Ye),Zt(),a.pendingContext&&(a.context=a.pendingContext,a.pendingContext=null),(e===null||e.child===null)&&(ol(t)?la(t):e===null||e.memoizedState.isDehydrated&&(t.flags&256)===0||(t.flags|=1024,Dt!==null&&(Pi(Dt),Dt=null))),Ae(t),null;case 26:return a=t.memoizedState,e===null?(la(t),a!==null?(Ae(t),ed(t,a)):(Ae(t),t.flags&=-16777217)):a?a!==e.memoizedState?(la(t),Ae(t),ed(t,a)):(Ae(t),t.flags&=-16777217):(e.memoizedProps!==n&&la(t),Ae(t),t.flags&=-16777217),null;case 27:Ca(t),a=bt.current;var l=t.type;if(e!==null&&t.stateNode!=null)e.memoizedProps!==n&&la(t);else{if(!n){if(t.stateNode===null)throw Error(f(166));return Ae(t),null}e=$e.current,ol(t)?mo(t):(e=Od(l,n,a),t.stateNode=e,la(t))}return Ae(t),null;case 5:if(Ca(t),a=t.type,e!==null&&t.stateNode!=null)e.memoizedProps!==n&&la(t);else{if(!n){if(t.stateNode===null)throw Error(f(166));return Ae(t),null}if(e=$e.current,ol(t))mo(t);else{switch(l=Vu(bt.current),e){case 1:e=l.createElementNS("http://www.w3.org/2000/svg",a);break;case 2:e=l.createElementNS("http://www.w3.org/1998/Math/MathML",a);break;default:switch(a){case"svg":e=l.createElementNS("http://www.w3.org/2000/svg",a);break;case"math":e=l.createElementNS("http://www.w3.org/1998/Math/MathML",a);break;case"script":e=l.createElement("div"),e.innerHTML="<script><\/script>",e=e.removeChild(e.firstChild);break;case"select":e=typeof n.is=="string"?l.createElement("select",{is:n.is}):l.createElement("select"),n.multiple?e.multiple=!0:n.size&&(e.size=n.size);break;default:e=typeof n.is=="string"?l.createElement(a,{is:n.is}):l.createElement(a)}}e[nt]=t,e[rt]=n;e:for(l=t.child;l!==null;){if(l.tag===5||l.tag===6)e.appendChild(l.stateNode);else if(l.tag!==4&&l.tag!==27&&l.child!==null){l.child.return=l,l=l.child;continue}if(l===t)break e;for(;l.sibling===null;){if(l.return===null||l.return===t)break e;l=l.return}l.sibling.return=l.return,l=l.sibling}t.stateNode=e;e:switch(Pe(e,a,n),a){case"button":case"input":case"select":case"textarea":e=!!n.autoFocus;break e;case"img":e=!0;break e;default:e=!1}e&&la(t)}}return Ae(t),t.flags&=-16777217,null;case 6:if(e&&t.stateNode!=null)e.memoizedProps!==n&&la(t);else{if(typeof n!="string"&&t.stateNode===null)throw Error(f(166));if(e=bt.current,ol(t)){if(e=t.stateNode,a=t.memoizedProps,n=null,l=ut,l!==null)switch(l.tag){case 27:case 5:n=l.memoizedProps}e[nt]=t,e=!!(e.nodeValue===a||n!==null&&n.suppressHydrationWarning===!0||Ed(e.nodeValue,a)),e||Za(t)}else e=Vu(e).createTextNode(n),e[nt]=t,t.stateNode=e}return Ae(t),null;case 13:if(n=t.memoizedState,e===null||e.memoizedState!==null&&e.memoizedState.dehydrated!==null){if(l=ol(t),n!==null&&n.dehydrated!==null){if(e===null){if(!l)throw Error(f(318));if(l=t.memoizedState,l=l!==null?l.dehydrated:null,!l)throw Error(f(317));l[nt]=t}else fl(),(t.flags&128)===0&&(t.memoizedState=null),t.flags|=4;Ae(t),l=!1}else Dt!==null&&(Pi(Dt),Dt=null),l=!0;if(!l)return t.flags&256?(Wt(t),t):(Wt(t),null)}if(Wt(t),(t.flags&128)!==0)return t.lanes=a,t;if(a=n!==null,e=e!==null&&e.memoizedState!==null,a){n=t.child,l=null,n.alternate!==null&&n.alternate.memoizedState!==null&&n.alternate.memoizedState.cachePool!==null&&(l=n.alternate.memoizedState.cachePool.pool);var u=null;n.memoizedState!==null&&n.memoizedState.cachePool!==null&&(u=n.memoizedState.cachePool.pool),u!==l&&(n.flags|=2048)}return a!==e&&a&&(t.child.flags|=8192),ku(t,t.updateQueue),Ae(t),null;case 4:return Zt(),e===null&&sr(t.stateNode.containerInfo),Ae(t),null;case 10:return ea(t.type),Ae(t),null;case 19:if(Ee(qe),l=t.memoizedState,l===null)return Ae(t),null;if(n=(t.flags&128)!==0,u=l.rendering,u===null)if(n)Ml(l,!1);else{if(Re!==0||e!==null&&(e.flags&128)!==0)for(e=t.child;e!==null;){if(u=_u(e),u!==null){for(t.flags|=128,Ml(l,!1),e=u.updateQueue,t.updateQueue=e,ku(t,e),t.subtreeFlags=0,e=a,a=t.child;a!==null;)Pf(a,e),a=a.sibling;return ve(qe,qe.current&1|2),t.child}e=e.sibling}l.tail!==null&&E()>Cu&&(t.flags|=128,n=!0,Ml(l,!1),t.lanes=4194304)}else{if(!n)if(e=_u(u),e!==null){if(t.flags|=128,n=!0,e=e.updateQueue,t.updateQueue=e,ku(t,e),Ml(l,!0),l.tail===null&&l.tailMode==="hidden"&&!u.alternate&&!se)return Ae(t),null}else 2*E()-l.renderingStartTime>Cu&&a!==536870912&&(t.flags|=128,n=!0,Ml(l,!1),t.lanes=4194304);l.isBackwards?(u.sibling=t.child,t.child=u):(e=l.last,e!==null?e.sibling=u:t.child=u,l.last=u)}return l.tail!==null?(t=l.tail,l.rendering=t,l.tail=t.sibling,l.renderingStartTime=E(),t.sibling=null,e=qe.current,ve(qe,n?e&1|2:e&1),t):(Ae(t),null);case 22:case 23:return Wt(t),Fc(),n=t.memoizedState!==null,e!==null?e.memoizedState!==null!==n&&(t.flags|=8192):n&&(t.flags|=8192),n?(a&536870912)!==0&&(t.flags&128)===0&&(Ae(t),t.subtreeFlags&6&&(t.flags|=8192)):Ae(t),a=t.updateQueue,a!==null&&ku(t,a.retryQueue),a=null,e!==null&&e.memoizedState!==null&&e.memoizedState.cachePool!==null&&(a=e.memoizedState.cachePool.pool),n=null,t.memoizedState!==null&&t.memoizedState.cachePool!==null&&(n=t.memoizedState.cachePool.pool),n!==a&&(t.flags|=2048),e!==null&&Ee(Ka),null;case 24:return a=null,e!==null&&(a=e.memoizedState.cache),t.memoizedState.cache!==a&&(t.flags|=2048),ea(Ye),Ae(t),null;case 25:return null}throw Error(f(156,t.tag))}function Ov(e,t){switch(Kc(t),t.tag){case 1:return e=t.flags,e&65536?(t.flags=e&-65537|128,t):null;case 3:return ea(Ye),Zt(),e=t.flags,(e&65536)!==0&&(e&128)===0?(t.flags=e&-65537|128,t):null;case 26:case 27:case 5:return Ca(t),null;case 13:if(Wt(t),e=t.memoizedState,e!==null&&e.dehydrated!==null){if(t.alternate===null)throw Error(f(340));fl()}return e=t.flags,e&65536?(t.flags=e&-65537|128,t):null;case 19:return Ee(qe),null;case 4:return Zt(),null;case 10:return ea(t.type),null;case 22:case 23:return Wt(t),Fc(),e!==null&&Ee(Ka),e=t.flags,e&65536?(t.flags=e&-65537|128,t):null;case 24:return ea(Ye),null;case 25:return null;default:return null}}function td(e,t){switch(Kc(t),t.tag){case 3:ea(Ye),Zt();break;case 26:case 27:case 5:Ca(t);break;case 4:Zt();break;case 13:Wt(t);break;case 19:Ee(qe);break;case 10:ea(t.type);break;case 22:case 23:Wt(t),Fc(),e!==null&&Ee(Ka);break;case 24:ea(Ye)}}var Mv={getCacheForType:function(e){var t=lt(Ye),a=t.data.get(e);return a===void 0&&(a=e(),t.data.set(e,a)),a}},jv=typeof WeakMap=="function"?WeakMap:Map,we=0,ye=null,te=null,ie=0,Se=0,gt=null,ua=!1,Un=!1,Zi=!1,ca=0,Re=0,za=0,an=0,Vi=0,Ot=0,kn=0,jl=null,Yt=null,Ki=!1,Ji=0,Cu=1/0,Hu=null,Ra=null,Bu=!1,nn=null,Dl=0,$i=0,Wi=null,Ul=0,Fi=null;function _t(){if((we&2)!==0&&ie!==0)return ie&-ie;if(H.T!==null){var e=wn;return e!==0?e:ur()}return ys()}function ad(){Ot===0&&(Ot=(ie&536870912)===0||se?vs():536870912);var e=wt.current;return e!==null&&(e.flags|=32),Ot}function ct(e,t,a){(e===ye&&Se===2||e.cancelPendingCommit!==null)&&(Cn(e,0),ia(e,ie,Ot,!1)),Pn(e,a),((we&2)===0||e!==ye)&&(e===ye&&((we&2)===0&&(an|=a),Re===4&&ia(e,ie,Ot,!1)),Gt(e))}function nd(e,t,a){if((we&6)!==0)throw Error(f(327));var n=!a&&(t&60)===0&&(t&e.expiredLanes)===0||Fn(e,t),l=n?kv(e,t):tr(e,t,!0),u=n;do{if(l===0){Un&&!n&&ia(e,t,0,!1);break}else if(l===6)ia(e,t,0,!ua);else{if(a=e.current.alternate,u&&!Dv(a)){l=tr(e,t,!1),u=!1;continue}if(l===2){if(u=t,e.errorRecoveryDisabledLanes&u)var c=0;else c=e.pendingLanes&-536870913,c=c!==0?c:c&536870912?536870912:0;if(c!==0){t=c;e:{var r=e;l=jl;var o=r.current.memoizedState.isDehydrated;if(o&&(Cn(r,c).flags|=256),c=tr(r,c,!1),c!==2){if(Zi&&!o){r.errorRecoveryDisabledLanes|=u,an|=u,l=4;break e}u=Yt,Yt=l,u!==null&&Pi(u)}l=c}if(u=!1,l!==2)continue}}if(l===1){Cn(e,0),ia(e,t,0,!0);break}e:{switch(n=e,l){case 0:case 1:throw Error(f(345));case 4:if((t&4194176)===t){ia(n,t,Ot,!ua);break e}break;case 2:Yt=null;break;case 3:case 5:break;default:throw Error(f(329))}if(n.finishedWork=a,n.finishedLanes=t,(t&62914560)===t&&(u=Ji+300-E(),10<u)){if(ia(n,t,Ot,!ua),Fl(n,0)!==0)break e;n.timeoutHandle=Nd(ld.bind(null,n,a,Yt,Hu,Ki,t,Ot,an,kn,ua,2,-0,0),u);break e}ld(n,a,Yt,Hu,Ki,t,Ot,an,kn,ua,0,-0,0)}}break}while(!0);Gt(e)}function Pi(e){Yt===null?Yt=e:Yt.push.apply(Yt,e)}function ld(e,t,a,n,l,u,c,r,o,m,x,w,_){var S=t.subtreeFlags;if((S&8192||(S&16785408)===16785408)&&(Yl={stylesheets:null,count:0,unsuspend:m0},Jf(t),t=p0(),t!==null)){e.cancelPendingCommit=t(fd.bind(null,e,a,n,l,c,r,o,1,w,_)),ia(e,u,c,!m);return}fd(e,a,n,l,c,r,o,x,w,_)}function Dv(e){for(var t=e;;){var a=t.tag;if((a===0||a===11||a===15)&&t.flags&16384&&(a=t.updateQueue,a!==null&&(a=a.stores,a!==null)))for(var n=0;n<a.length;n++){var l=a[n],u=l.getSnapshot;l=l.value;try{if(!mt(u(),l))return!1}catch{return!1}}if(a=t.child,t.subtreeFlags&16384&&a!==null)a.return=t,t=a;else{if(t===e)break;for(;t.sibling===null;){if(t.return===null||t.return===e)return!0;t=t.return}t.sibling.return=t.return,t=t.sibling}}return!0}function ia(e,t,a,n){t&=~Vi,t&=~an,e.suspendedLanes|=t,e.pingedLanes&=~t,n&&(e.warmLanes|=t),n=e.expirationTimes;for(var l=t;0<l;){var u=31-ht(l),c=1<<u;n[u]=-1,l&=~c}a!==0&&gs(e,a,t)}function qu(){return(we&6)===0?(kl(0),!1):!0}function Ii(){if(te!==null){if(Se===0)var e=te.return;else e=te,It=Pa=null,ui(e),En=null,vl=0,e=te;for(;e!==null;)td(e.alternate,e),e=e.return;te=null}}function Cn(e,t){e.finishedWork=null,e.finishedLanes=0;var a=e.timeoutHandle;a!==-1&&(e.timeoutHandle=-1,Pv(a)),a=e.cancelPendingCommit,a!==null&&(e.cancelPendingCommit=null,a()),Ii(),ye=e,te=a=Na(e.current,null),ie=t,Se=0,gt=null,ua=!1,Un=Fn(e,t),Zi=!1,kn=Ot=Vi=an=za=Re=0,Yt=jl=null,Ki=!1,(t&8)!==0&&(t|=t&32);var n=e.entangledLanes;if(n!==0)for(e=e.entanglements,n&=t;0<n;){var l=31-ht(n),u=1<<l;t|=e[l],n&=~u}return ca=t,su(),a}function ud(e,t){F=null,H.H=qt,t===hl?(t=bo(),Se=3):t===po?(t=bo(),Se=4):Se=t===_f?8:t!==null&&typeof t=="object"&&typeof t.then=="function"?6:1,gt=t,te===null&&(Re=1,Ru(e,Tt(t,e.current)))}function cd(){var e=H.H;return H.H=qt,e===null?qt:e}function id(){var e=H.A;return H.A=Mv,e}function er(){Re=4,ua||(ie&4194176)!==ie&&wt.current!==null||(Un=!0),(za&134217727)===0&&(an&134217727)===0||ye===null||ia(ye,ie,Ot,!1)}function tr(e,t,a){var n=we;we|=2;var l=cd(),u=id();(ye!==e||ie!==t)&&(Hu=null,Cn(e,t)),t=!1;var c=Re;e:do try{if(Se!==0&&te!==null){var r=te,o=gt;switch(Se){case 8:Ii(),c=6;break e;case 3:case 2:case 6:wt.current===null&&(t=!0);var m=Se;if(Se=0,gt=null,Hn(e,r,o,m),a&&Un){c=0;break e}break;default:m=Se,Se=0,gt=null,Hn(e,r,o,m)}}Uv(),c=Re;break}catch(x){ud(e,x)}while(!0);return t&&e.shellSuspendCounter++,It=Pa=null,we=n,H.H=l,H.A=u,te===null&&(ye=null,ie=0,su()),c}function Uv(){for(;te!==null;)rd(te)}function kv(e,t){var a=we;we|=2;var n=cd(),l=id();ye!==e||ie!==t?(Hu=null,Cu=E()+500,Cn(e,t)):Un=Fn(e,t);e:do try{if(Se!==0&&te!==null){t=te;var u=gt;t:switch(Se){case 1:Se=0,gt=null,Hn(e,t,u,1);break;case 2:if(go(u)){Se=0,gt=null,sd(t);break}t=function(){Se===2&&ye===e&&(Se=7),Gt(e)},u.then(t,t);break e;case 3:Se=7;break e;case 4:Se=5;break e;case 7:go(u)?(Se=0,gt=null,sd(t)):(Se=0,gt=null,Hn(e,t,u,7));break;case 5:var c=null;switch(te.tag){case 26:c=te.memoizedState;case 5:case 27:var r=te;if(!c||Bd(c)){Se=0,gt=null;var o=r.sibling;if(o!==null)te=o;else{var m=r.return;m!==null?(te=m,Yu(m)):te=null}break t}}Se=0,gt=null,Hn(e,t,u,5);break;case 6:Se=0,gt=null,Hn(e,t,u,6);break;case 8:Ii(),Re=6;break e;default:throw Error(f(462))}}Cv();break}catch(x){ud(e,x)}while(!0);return It=Pa=null,H.H=n,H.A=l,we=a,te!==null?0:(ye=null,ie=0,su(),Re)}function Cv(){for(;te!==null&&!yc();)rd(te)}function rd(e){var t=Of(e.alternate,e,ca);e.memoizedProps=e.pendingProps,t===null?Yu(e):te=t}function sd(e){var t=e,a=t.alternate;switch(t.tag){case 15:case 0:t=Ef(a,t,t.pendingProps,t.type,void 0,ie);break;case 11:t=Ef(a,t,t.pendingProps,t.type.render,t.ref,ie);break;case 5:ui(t);default:td(a,t),t=te=Pf(t,ca),t=Of(a,t,ca)}e.memoizedProps=e.pendingProps,t===null?Yu(e):te=t}function Hn(e,t,a,n){It=Pa=null,ui(t),En=null,vl=0;var l=t.return;try{if(Ev(e,l,t,a,ie)){Re=1,Ru(e,Tt(a,e.current)),te=null;return}}catch(u){if(l!==null)throw te=l,u;Re=1,Ru(e,Tt(a,e.current)),te=null;return}t.flags&32768?(se||n===1?e=!0:Un||(ie&536870912)!==0?e=!1:(ua=e=!0,(n===2||n===3||n===6)&&(n=wt.current,n!==null&&n.tag===13&&(n.flags|=16384))),od(t,e)):Yu(t)}function Yu(e){var t=e;do{if((t.flags&32768)!==0){od(t,ua);return}e=t.return;var a=Rv(t.alternate,t,ca);if(a!==null){te=a;return}if(t=t.sibling,t!==null){te=t;return}te=t=e}while(t!==null);Re===0&&(Re=5)}function od(e,t){do{var a=Ov(e.alternate,e);if(a!==null){a.flags&=32767,te=a;return}if(a=e.return,a!==null&&(a.flags|=32768,a.subtreeFlags=0,a.deletions=null),!t&&(e=e.sibling,e!==null)){te=e;return}te=e=a}while(e!==null);Re=6,te=null}function fd(e,t,a,n,l,u,c,r,o,m){var x=H.T,w=j.p;try{j.p=2,H.T=null,Hv(e,t,a,n,w,l,u,c,r,o,m)}finally{H.T=x,j.p=w}}function Hv(e,t,a,n,l,u,c,r){do Bn();while(nn!==null);if((we&6)!==0)throw Error(f(327));var o=e.finishedWork;if(n=e.finishedLanes,o===null)return null;if(e.finishedWork=null,e.finishedLanes=0,o===e.current)throw Error(f(177));e.callbackNode=null,e.callbackPriority=0,e.cancelPendingCommit=null;var m=o.lanes|o.childLanes;if(m|=Qc,vm(e,n,m,u,c,r),e===ye&&(te=ye=null,ie=0),(o.subtreeFlags&10256)===0&&(o.flags&10256)===0||Bu||(Bu=!0,$i=m,Wi=a,Gv(at,function(){return Bn(),null})),a=(o.flags&15990)!==0,(o.subtreeFlags&15990)!==0||a?(a=H.T,H.T=null,u=j.p,j.p=2,c=we,we|=4,wv(e,o),Zf(o,e),iv(hr,e.containerInfo),Pu=!!dr,hr=dr=null,e.current=o,Gf(e,o.alternate,o),Sc(),we=c,j.p=u,H.T=a):e.current=o,Bu?(Bu=!1,nn=e,Dl=n):dd(e,m),m=e.pendingLanes,m===0&&(Ra=null),om(o.stateNode),Gt(e),t!==null)for(l=e.onRecoverableError,o=0;o<t.length;o++)m=t[o],l(m.value,{componentStack:m.stack});return(Dl&3)!==0&&Bn(),m=e.pendingLanes,(n&4194218)!==0&&(m&42)!==0?e===Fi?Ul++:(Ul=0,Fi=e):Ul=0,kl(0),null}function dd(e,t){(e.pooledCacheLanes&=t)===0&&(t=e.pooledCache,t!=null&&(e.pooledCache=null,gl(t)))}function Bn(){if(nn!==null){var e=nn,t=$i;$i=0;var a=bs(Dl),n=H.T,l=j.p;try{if(j.p=32>a?32:a,H.T=null,nn===null)var u=!1;else{a=Wi,Wi=null;var c=nn,r=Dl;if(nn=null,Dl=0,(we&6)!==0)throw Error(f(331));var o=we;if(we|=4,Wf(c.current),Kf(c,c.current,r,a),we=o,kl(0,!1),dt&&typeof dt.onPostCommitFiberRoot=="function")try{dt.onPostCommitFiberRoot(Wn,c)}catch{}u=!0}return u}finally{j.p=l,H.T=n,dd(e,t)}}return!1}function hd(e,t,a){t=Tt(a,t),t=bi(e.stateNode,t,2),e=Ta(e,t,2),e!==null&&(Pn(e,2),Gt(e))}function be(e,t,a){if(e.tag===3)hd(e,e,a);else for(;t!==null;){if(t.tag===3){hd(t,e,a);break}else if(t.tag===1){var n=t.stateNode;if(typeof t.type.getDerivedStateFromError=="function"||typeof n.componentDidCatch=="function"&&(Ra===null||!Ra.has(n))){e=Tt(a,e),a=pf(2),n=Ta(t,a,2),n!==null&&(gf(a,n,t,e),Pn(n,2),Gt(n));break}}t=t.return}}function ar(e,t,a){var n=e.pingCache;if(n===null){n=e.pingCache=new jv;var l=new Set;n.set(t,l)}else l=n.get(t),l===void 0&&(l=new Set,n.set(t,l));l.has(a)||(Zi=!0,l.add(a),e=Bv.bind(null,e,t,a),t.then(e,e))}function Bv(e,t,a){var n=e.pingCache;n!==null&&n.delete(t),e.pingedLanes|=e.suspendedLanes&a,e.warmLanes&=~a,ye===e&&(ie&a)===a&&(Re===4||Re===3&&(ie&62914560)===ie&&300>E()-Ji?(we&2)===0&&Cn(e,0):Vi|=a,kn===ie&&(kn=0)),Gt(e)}function md(e,t){t===0&&(t=ps()),e=va(e,t),e!==null&&(Pn(e,t),Gt(e))}function qv(e){var t=e.memoizedState,a=0;t!==null&&(a=t.retryLane),md(e,a)}function Yv(e,t){var a=0;switch(e.tag){case 13:var n=e.stateNode,l=e.memoizedState;l!==null&&(a=l.retryLane);break;case 19:n=e.stateNode;break;case 22:n=e.stateNode._retryCache;break;default:throw Error(f(314))}n!==null&&n.delete(t),md(e,a)}function Gv(e,t){return Jn(e,t)}var Gu=null,qn=null,nr=!1,Lu=!1,lr=!1,ln=0;function Gt(e){e!==qn&&e.next===null&&(qn===null?Gu=qn=e:qn=qn.next=e),Lu=!0,nr||(nr=!0,Xv(Lv))}function kl(e,t){if(!lr&&Lu){lr=!0;do for(var a=!1,n=Gu;n!==null;){if(e!==0){var l=n.pendingLanes;if(l===0)var u=0;else{var c=n.suspendedLanes,r=n.pingedLanes;u=(1<<31-ht(42|e)+1)-1,u&=l&~(c&~r),u=u&201326677?u&201326677|1:u?u|2:0}u!==0&&(a=!0,gd(n,u))}else u=ie,u=Fl(n,n===ye?u:0),(u&3)===0||Fn(n,u)||(a=!0,gd(n,u));n=n.next}while(a);lr=!1}}function Lv(){Lu=nr=!1;var e=0;ln!==0&&(Fv()&&(e=ln),ln=0);for(var t=E(),a=null,n=Gu;n!==null;){var l=n.next,u=vd(n,t);u===0?(n.next=null,a===null?Gu=l:a.next=l,l===null&&(qn=a)):(a=n,(e!==0||(u&3)!==0)&&(Lu=!0)),n=l}kl(e)}function vd(e,t){for(var a=e.suspendedLanes,n=e.pingedLanes,l=e.expirationTimes,u=e.pendingLanes&-62914561;0<u;){var c=31-ht(u),r=1<<c,o=l[c];o===-1?((r&a)===0||(r&n)!==0)&&(l[c]=mm(r,t)):o<=t&&(e.expiredLanes|=r),u&=~r}if(t=ye,a=ie,a=Fl(e,e===t?a:0),n=e.callbackNode,a===0||e===t&&Se===2||e.cancelPendingCommit!==null)return n!==null&&n!==null&&rn(n),e.callbackNode=null,e.callbackPriority=0;if((a&3)===0||Fn(e,a)){if(t=a&-a,t===e.callbackPriority)return t;switch(n!==null&&rn(n),bs(a)){case 2:case 8:a=tt;break;case 32:a=at;break;case 268435456:a=ms;break;default:a=at}return n=pd.bind(null,e),a=Jn(a,n),e.callbackPriority=t,e.callbackNode=a,t}return n!==null&&n!==null&&rn(n),e.callbackPriority=2,e.callbackNode=null,2}function pd(e,t){var a=e.callbackNode;if(Bn()&&e.callbackNode!==a)return null;var n=ie;return n=Fl(e,e===ye?n:0),n===0?null:(nd(e,n,t),vd(e,E()),e.callbackNode!=null&&e.callbackNode===a?pd.bind(null,e):null)}function gd(e,t){if(Bn())return null;nd(e,t,!0)}function Xv(e){Iv(function(){(we&6)!==0?Jn(Be,e):e()})}function ur(){return ln===0&&(ln=vs()),ln}function _d(e){return e==null||typeof e=="symbol"||typeof e=="boolean"?null:typeof e=="function"?e:au(""+e)}function bd(e,t){var a=t.ownerDocument.createElement("input");return a.name=t.name,a.value=t.value,e.id&&a.setAttribute("form",e.id),t.parentNode.insertBefore(a,t),e=new FormData(e),a.parentNode.removeChild(a),e}function Qv(e,t,a,n,l){if(t==="submit"&&a&&a.stateNode===l){var u=_d((l[rt]||null).action),c=n.submitter;c&&(t=(t=c[rt]||null)?_d(t.formAction):c.getAttribute("formAction"),t!==null&&(u=t,c=null));var r=new cu("action","action",null,n,l);e.push({event:r,listeners:[{instance:null,listener:function(){if(n.defaultPrevented){if(ln!==0){var o=c?bd(l,c):new FormData(l);mi(a,{pending:!0,data:o,method:l.method,action:u},null,o)}}else typeof u=="function"&&(r.preventDefault(),o=c?bd(l,c):new FormData(l),mi(a,{pending:!0,data:o,method:l.method,action:u},u,o))},currentTarget:l}]})}}for(var cr=0;cr<so.length;cr++){var ir=so[cr],Zv=ir.toLowerCase(),Vv=ir[0].toUpperCase()+ir.slice(1);jt(Zv,"on"+Vv)}jt(lo,"onAnimationEnd"),jt(uo,"onAnimationIteration"),jt(co,"onAnimationStart"),jt("dblclick","onDoubleClick"),jt("focusin","onFocus"),jt("focusout","onBlur"),jt(sv,"onTransitionRun"),jt(ov,"onTransitionStart"),jt(fv,"onTransitionCancel"),jt(io,"onTransitionEnd"),dn("onMouseEnter",["mouseout","mouseover"]),dn("onMouseLeave",["mouseout","mouseover"]),dn("onPointerEnter",["pointerout","pointerover"]),dn("onPointerLeave",["pointerout","pointerover"]),qa("onChange","change click focusin focusout input keydown keyup selectionchange".split(" ")),qa("onSelect","focusout contextmenu dragend focusin keydown keyup mousedown mouseup selectionchange".split(" ")),qa("onBeforeInput",["compositionend","keypress","textInput","paste"]),qa("onCompositionEnd","compositionend focusout keydown keypress keyup mousedown".split(" ")),qa("onCompositionStart","compositionstart focusout keydown keypress keyup mousedown".split(" ")),qa("onCompositionUpdate","compositionupdate focusout keydown keypress keyup mousedown".split(" "));var Cl="abort canplay canplaythrough durationchange emptied encrypted ended error loadeddata loadedmetadata loadstart pause play playing progress ratechange resize seeked seeking stalled suspend timeupdate volumechange waiting".split(" "),Kv=new Set("beforetoggle cancel close invalid load scroll scrollend toggle".split(" ").concat(Cl));function yd(e,t){t=(t&4)!==0;for(var a=0;a<e.length;a++){var n=e[a],l=n.event;n=n.listeners;e:{var u=void 0;if(t)for(var c=n.length-1;0<=c;c--){var r=n[c],o=r.instance,m=r.currentTarget;if(r=r.listener,o!==u&&l.isPropagationStopped())break e;u=r,l.currentTarget=m;try{u(l)}catch(x){zu(x)}l.currentTarget=null,u=o}else for(c=0;c<n.length;c++){if(r=n[c],o=r.instance,m=r.currentTarget,r=r.listener,o!==u&&l.isPropagationStopped())break e;u=r,l.currentTarget=m;try{u(l)}catch(x){zu(x)}l.currentTarget=null,u=o}}}}function le(e,t){var a=t[Tc];a===void 0&&(a=t[Tc]=new Set);var n=e+"__bubble";a.has(n)||(Sd(t,e,2,!1),a.add(n))}function rr(e,t,a){var n=0;t&&(n|=4),Sd(a,e,n,t)}var Xu="_reactListening"+Math.random().toString(36).slice(2);function sr(e){if(!e[Xu]){e[Xu]=!0,xs.forEach(function(a){a!=="selectionchange"&&(Kv.has(a)||rr(a,!1,e),rr(a,!0,e))});var t=e.nodeType===9?e:e.ownerDocument;t===null||t[Xu]||(t[Xu]=!0,rr("selectionchange",!1,t))}}function Sd(e,t,a,n){switch(Qd(t)){case 2:var l=b0;break;case 8:l=y0;break;default:l=xr}a=l.bind(null,t,a,e),l=void 0,!Mc||t!=="touchstart"&&t!=="touchmove"&&t!=="wheel"||(l=!0),n?l!==void 0?e.addEventListener(t,a,{capture:!0,passive:l}):e.addEventListener(t,a,!0):l!==void 0?e.addEventListener(t,a,{passive:l}):e.addEventListener(t,a,!1)}function or(e,t,a,n,l){var u=n;if((t&1)===0&&(t&2)===0&&n!==null)e:for(;;){if(n===null)return;var c=n.tag;if(c===3||c===4){var r=n.stateNode.containerInfo;if(r===l||r.nodeType===8&&r.parentNode===l)break;if(c===4)for(c=n.return;c!==null;){var o=c.tag;if((o===3||o===4)&&(o=c.stateNode.containerInfo,o===l||o.nodeType===8&&o.parentNode===l))return;c=c.return}for(;r!==null;){if(c=Ba(r),c===null)return;if(o=c.tag,o===5||o===6||o===26||o===27){n=u=c;continue e}r=r.parentNode}}n=n.return}Us(function(){var m=u,x=Rc(a),w=[];e:{var _=ro.get(e);if(_!==void 0){var S=cu,k=e;switch(e){case"keypress":if(lu(a)===0)break e;case"keydown":case"keyup":S=Ym;break;case"focusin":k="focus",S=kc;break;case"focusout":k="blur",S=kc;break;case"beforeblur":case"afterblur":S=kc;break;case"click":if(a.button===2)break e;case"auxclick":case"dblclick":case"mousedown":case"mousemove":case"mouseup":case"mouseout":case"mouseover":case"contextmenu":S=Hs;break;case"drag":case"dragend":case"dragenter":case"dragexit":case"dragleave":case"dragover":case"dragstart":case"drop":S=zm;break;case"touchcancel":case"touchend":case"touchmove":case"touchstart":S=Xm;break;case lo:case uo:case co:S=Mm;break;case io:S=Zm;break;case"scroll":case"scrollend":S=wm;break;case"wheel":S=Km;break;case"copy":case"cut":case"paste":S=Dm;break;case"gotpointercapture":case"lostpointercapture":case"pointercancel":case"pointerdown":case"pointermove":case"pointerout":case"pointerover":case"pointerup":S=qs;break;case"toggle":case"beforetoggle":S=$m}var V=(t&4)!==0,Oe=!V&&(e==="scroll"||e==="scrollend"),p=V?_!==null?_+"Capture":null:_;V=[];for(var h=m,g;h!==null;){var T=h;if(g=T.stateNode,T=T.tag,T!==5&&T!==26&&T!==27||g===null||p===null||(T=tl(h,p),T!=null&&V.push(Hl(h,T,g))),Oe)break;h=h.return}0<V.length&&(_=new S(_,k,null,a,x),w.push({event:_,listeners:V}))}}if((t&7)===0){e:{if(_=e==="mouseover"||e==="pointerover",S=e==="mouseout"||e==="pointerout",_&&a!==zc&&(k=a.relatedTarget||a.fromElement)&&(Ba(k)||k[sn]))break e;if((S||_)&&(_=x.window===x?x:(_=x.ownerDocument)?_.defaultView||_.parentWindow:window,S?(k=a.relatedTarget||a.toElement,S=m,k=k?Ba(k):null,k!==null&&(Oe=A(k),V=k.tag,k!==Oe||V!==5&&V!==27&&V!==6)&&(k=null)):(S=null,k=m),S!==k)){if(V=Hs,T="onMouseLeave",p="onMouseEnter",h="mouse",(e==="pointerout"||e==="pointerover")&&(V=qs,T="onPointerLeave",p="onPointerEnter",h="pointer"),Oe=S==null?_:el(S),g=k==null?_:el(k),_=new V(T,h+"leave",S,a,x),_.target=Oe,_.relatedTarget=g,T=null,Ba(x)===m&&(V=new V(p,h+"enter",k,a,x),V.target=g,V.relatedTarget=Oe,T=V),Oe=T,S&&k)t:{for(V=S,p=k,h=0,g=V;g;g=Yn(g))h++;for(g=0,T=p;T;T=Yn(T))g++;for(;0<h-g;)V=Yn(V),h--;for(;0<g-h;)p=Yn(p),g--;for(;h--;){if(V===p||p!==null&&V===p.alternate)break t;V=Yn(V),p=Yn(p)}V=null}else V=null;S!==null&&xd(w,_,S,V,!1),k!==null&&Oe!==null&&xd(w,Oe,k,V,!0)}}e:{if(_=m?el(m):window,S=_.nodeName&&_.nodeName.toLowerCase(),S==="select"||S==="input"&&_.type==="file")var U=Ks;else if(Zs(_))if(Js)U=uv;else{U=nv;var ee=av}else S=_.nodeName,!S||S.toLowerCase()!=="input"||_.type!=="checkbox"&&_.type!=="radio"?m&&Nc(m.elementType)&&(U=Ks):U=lv;if(U&&(U=U(e,m))){Vs(w,U,a,x);break e}ee&&ee(e,_,m),e==="focusout"&&m&&_.type==="number"&&m.memoizedProps.value!=null&&wc(_,"number",_.value)}switch(ee=m?el(m):window,e){case"focusin":(Zs(ee)||ee.contentEditable==="true")&&(_n=ee,Gc=m,sl=null);break;case"focusout":sl=Gc=_n=null;break;case"mousedown":Lc=!0;break;case"contextmenu":case"mouseup":case"dragend":Lc=!1,ao(w,a,x);break;case"selectionchange":if(rv)break;case"keydown":case"keyup":ao(w,a,x)}var C;if(Hc)e:{switch(e){case"compositionstart":var L="onCompositionStart";break e;case"compositionend":L="onCompositionEnd";break e;case"compositionupdate":L="onCompositionUpdate";break e}L=void 0}else gn?Xs(e,a)&&(L="onCompositionEnd"):e==="keydown"&&a.keyCode===229&&(L="onCompositionStart");L&&(Ys&&a.locale!=="ko"&&(gn||L!=="onCompositionStart"?L==="onCompositionEnd"&&gn&&(C=ks()):(ma=x,jc="value"in ma?ma.value:ma.textContent,gn=!0)),ee=Qu(m,L),0<ee.length&&(L=new Bs(L,e,null,a,x),w.push({event:L,listeners:ee}),C?L.data=C:(C=Qs(a),C!==null&&(L.data=C)))),(C=Fm?Pm(e,a):Im(e,a))&&(L=Qu(m,"onBeforeInput"),0<L.length&&(ee=new Bs("onBeforeInput","beforeinput",null,a,x),w.push({event:ee,listeners:L}),ee.data=C)),Qv(w,e,m,a,x)}yd(w,t)})}function Hl(e,t,a){return{instance:e,listener:t,currentTarget:a}}function Qu(e,t){for(var a=t+"Capture",n=[];e!==null;){var l=e,u=l.stateNode;l=l.tag,l!==5&&l!==26&&l!==27||u===null||(l=tl(e,a),l!=null&&n.unshift(Hl(e,l,u)),l=tl(e,t),l!=null&&n.push(Hl(e,l,u))),e=e.return}return n}function Yn(e){if(e===null)return null;do e=e.return;while(e&&e.tag!==5&&e.tag!==27);return e||null}function xd(e,t,a,n,l){for(var u=t._reactName,c=[];a!==null&&a!==n;){var r=a,o=r.alternate,m=r.stateNode;if(r=r.tag,o!==null&&o===n)break;r!==5&&r!==26&&r!==27||m===null||(o=m,l?(m=tl(a,u),m!=null&&c.unshift(Hl(a,m,o))):l||(m=tl(a,u),m!=null&&c.push(Hl(a,m,o)))),a=a.return}c.length!==0&&e.push({event:t,listeners:c})}var Jv=/\r\n?/g,$v=/\u0000|\uFFFD/g;function Td(e){return(typeof e=="string"?e:""+e).replace(Jv,`
`).replace($v,"")}function Ed(e,t){return t=Td(t),Td(e)===t}function Zu(){}function ge(e,t,a,n,l,u){switch(a){case"children":typeof n=="string"?t==="body"||t==="textarea"&&n===""||mn(e,n):(typeof n=="number"||typeof n=="bigint")&&t!=="body"&&mn(e,""+n);break;case"className":Il(e,"class",n);break;case"tabIndex":Il(e,"tabindex",n);break;case"dir":case"role":case"viewBox":case"width":case"height":Il(e,a,n);break;case"style":js(e,n,u);break;case"data":if(t!=="object"){Il(e,"data",n);break}case"src":case"href":if(n===""&&(t!=="a"||a!=="href")){e.removeAttribute(a);break}if(n==null||typeof n=="function"||typeof n=="symbol"||typeof n=="boolean"){e.removeAttribute(a);break}n=au(""+n),e.setAttribute(a,n);break;case"action":case"formAction":if(typeof n=="function"){e.setAttribute(a,"javascript:throw new Error('A React form was unexpectedly submitted. If you called form.submit() manually, consider using form.requestSubmit() instead. If you\\'re trying to use event.stopPropagation() in a submit event handler, consider also calling event.preventDefault().')");break}else typeof u=="function"&&(a==="formAction"?(t!=="input"&&ge(e,t,"name",l.name,l,null),ge(e,t,"formEncType",l.formEncType,l,null),ge(e,t,"formMethod",l.formMethod,l,null),ge(e,t,"formTarget",l.formTarget,l,null)):(ge(e,t,"encType",l.encType,l,null),ge(e,t,"method",l.method,l,null),ge(e,t,"target",l.target,l,null)));if(n==null||typeof n=="symbol"||typeof n=="boolean"){e.removeAttribute(a);break}n=au(""+n),e.setAttribute(a,n);break;case"onClick":n!=null&&(e.onclick=Zu);break;case"onScroll":n!=null&&le("scroll",e);break;case"onScrollEnd":n!=null&&le("scrollend",e);break;case"dangerouslySetInnerHTML":if(n!=null){if(typeof n!="object"||!("__html"in n))throw Error(f(61));if(a=n.__html,a!=null){if(l.children!=null)throw Error(f(60));e.innerHTML=a}}break;case"multiple":e.multiple=n&&typeof n!="function"&&typeof n!="symbol";break;case"muted":e.muted=n&&typeof n!="function"&&typeof n!="symbol";break;case"suppressContentEditableWarning":case"suppressHydrationWarning":case"defaultValue":case"defaultChecked":case"innerHTML":case"ref":break;case"autoFocus":break;case"xlinkHref":if(n==null||typeof n=="function"||typeof n=="boolean"||typeof n=="symbol"){e.removeAttribute("xlink:href");break}a=au(""+n),e.setAttributeNS("http://www.w3.org/1999/xlink","xlink:href",a);break;case"contentEditable":case"spellCheck":case"draggable":case"value":case"autoReverse":case"externalResourcesRequired":case"focusable":case"preserveAlpha":n!=null&&typeof n!="function"&&typeof n!="symbol"?e.setAttribute(a,""+n):e.removeAttribute(a);break;case"inert":case"allowFullScreen":case"async":case"autoPlay":case"controls":case"default":case"defer":case"disabled":case"disablePictureInPicture":case"disableRemotePlayback":case"formNoValidate":case"hidden":case"loop":case"noModule":case"noValidate":case"open":case"playsInline":case"readOnly":case"required":case"reversed":case"scoped":case"seamless":case"itemScope":n&&typeof n!="function"&&typeof n!="symbol"?e.setAttribute(a,""):e.removeAttribute(a);break;case"capture":case"download":n===!0?e.setAttribute(a,""):n!==!1&&n!=null&&typeof n!="function"&&typeof n!="symbol"?e.setAttribute(a,n):e.removeAttribute(a);break;case"cols":case"rows":case"size":case"span":n!=null&&typeof n!="function"&&typeof n!="symbol"&&!isNaN(n)&&1<=n?e.setAttribute(a,n):e.removeAttribute(a);break;case"rowSpan":case"start":n==null||typeof n=="function"||typeof n=="symbol"||isNaN(n)?e.removeAttribute(a):e.setAttribute(a,n);break;case"popover":le("beforetoggle",e),le("toggle",e),Pl(e,"popover",n);break;case"xlinkActuate":Kt(e,"http://www.w3.org/1999/xlink","xlink:actuate",n);break;case"xlinkArcrole":Kt(e,"http://www.w3.org/1999/xlink","xlink:arcrole",n);break;case"xlinkRole":Kt(e,"http://www.w3.org/1999/xlink","xlink:role",n);break;case"xlinkShow":Kt(e,"http://www.w3.org/1999/xlink","xlink:show",n);break;case"xlinkTitle":Kt(e,"http://www.w3.org/1999/xlink","xlink:title",n);break;case"xlinkType":Kt(e,"http://www.w3.org/1999/xlink","xlink:type",n);break;case"xmlBase":Kt(e,"http://www.w3.org/XML/1998/namespace","xml:base",n);break;case"xmlLang":Kt(e,"http://www.w3.org/XML/1998/namespace","xml:lang",n);break;case"xmlSpace":Kt(e,"http://www.w3.org/XML/1998/namespace","xml:space",n);break;case"is":Pl(e,"is",n);break;case"innerText":case"textContent":break;default:(!(2<a.length)||a[0]!=="o"&&a[0]!=="O"||a[1]!=="n"&&a[1]!=="N")&&(a=Em.get(a)||a,Pl(e,a,n))}}function fr(e,t,a,n,l,u){switch(a){case"style":js(e,n,u);break;case"dangerouslySetInnerHTML":if(n!=null){if(typeof n!="object"||!("__html"in n))throw Error(f(61));if(a=n.__html,a!=null){if(l.children!=null)throw Error(f(60));e.innerHTML=a}}break;case"children":typeof n=="string"?mn(e,n):(typeof n=="number"||typeof n=="bigint")&&mn(e,""+n);break;case"onScroll":n!=null&&le("scroll",e);break;case"onScrollEnd":n!=null&&le("scrollend",e);break;case"onClick":n!=null&&(e.onclick=Zu);break;case"suppressContentEditableWarning":case"suppressHydrationWarning":case"innerHTML":case"ref":break;case"innerText":case"textContent":break;default:if(!Ts.hasOwnProperty(a))e:{if(a[0]==="o"&&a[1]==="n"&&(l=a.endsWith("Capture"),t=a.slice(2,l?a.length-7:void 0),u=e[rt]||null,u=u!=null?u[a]:null,typeof u=="function"&&e.removeEventListener(t,u,l),typeof n=="function")){typeof u!="function"&&u!==null&&(a in e?e[a]=null:e.hasAttribute(a)&&e.removeAttribute(a)),e.addEventListener(t,n,l);break e}a in e?e[a]=n:n===!0?e.setAttribute(a,""):Pl(e,a,n)}}}function Pe(e,t,a){switch(t){case"div":case"span":case"svg":case"path":case"a":case"g":case"p":case"li":break;case"img":le("error",e),le("load",e);var n=!1,l=!1,u;for(u in a)if(a.hasOwnProperty(u)){var c=a[u];if(c!=null)switch(u){case"src":n=!0;break;case"srcSet":l=!0;break;case"children":case"dangerouslySetInnerHTML":throw Error(f(137,t));default:ge(e,t,u,c,a,null)}}l&&ge(e,t,"srcSet",a.srcSet,a,null),n&&ge(e,t,"src",a.src,a,null);return;case"input":le("invalid",e);var r=u=c=l=null,o=null,m=null;for(n in a)if(a.hasOwnProperty(n)){var x=a[n];if(x!=null)switch(n){case"name":l=x;break;case"type":c=x;break;case"checked":o=x;break;case"defaultChecked":m=x;break;case"value":u=x;break;case"defaultValue":r=x;break;case"children":case"dangerouslySetInnerHTML":if(x!=null)throw Error(f(137,t));break;default:ge(e,t,n,x,a,null)}}zs(e,u,r,o,m,c,l,!1),eu(e);return;case"select":le("invalid",e),n=c=u=null;for(l in a)if(a.hasOwnProperty(l)&&(r=a[l],r!=null))switch(l){case"value":u=r;break;case"defaultValue":c=r;break;case"multiple":n=r;default:ge(e,t,l,r,a,null)}t=u,a=c,e.multiple=!!n,t!=null?hn(e,!!n,t,!1):a!=null&&hn(e,!!n,a,!0);return;case"textarea":le("invalid",e),u=l=n=null;for(c in a)if(a.hasOwnProperty(c)&&(r=a[c],r!=null))switch(c){case"value":n=r;break;case"defaultValue":l=r;break;case"children":u=r;break;case"dangerouslySetInnerHTML":if(r!=null)throw Error(f(91));break;default:ge(e,t,c,r,a,null)}Os(e,n,l,u),eu(e);return;case"option":for(o in a)if(a.hasOwnProperty(o)&&(n=a[o],n!=null))switch(o){case"selected":e.selected=n&&typeof n!="function"&&typeof n!="symbol";break;default:ge(e,t,o,n,a,null)}return;case"dialog":le("cancel",e),le("close",e);break;case"iframe":case"object":le("load",e);break;case"video":case"audio":for(n=0;n<Cl.length;n++)le(Cl[n],e);break;case"image":le("error",e),le("load",e);break;case"details":le("toggle",e);break;case"embed":case"source":case"link":le("error",e),le("load",e);case"area":case"base":case"br":case"col":case"hr":case"keygen":case"meta":case"param":case"track":case"wbr":case"menuitem":for(m in a)if(a.hasOwnProperty(m)&&(n=a[m],n!=null))switch(m){case"children":case"dangerouslySetInnerHTML":throw Error(f(137,t));default:ge(e,t,m,n,a,null)}return;default:if(Nc(t)){for(x in a)a.hasOwnProperty(x)&&(n=a[x],n!==void 0&&fr(e,t,x,n,a,void 0));return}}for(r in a)a.hasOwnProperty(r)&&(n=a[r],n!=null&&ge(e,t,r,n,a,null))}function Wv(e,t,a,n){switch(t){case"div":case"span":case"svg":case"path":case"a":case"g":case"p":case"li":break;case"input":var l=null,u=null,c=null,r=null,o=null,m=null,x=null;for(S in a){var w=a[S];if(a.hasOwnProperty(S)&&w!=null)switch(S){case"checked":break;case"value":break;case"defaultValue":o=w;default:n.hasOwnProperty(S)||ge(e,t,S,null,n,w)}}for(var _ in n){var S=n[_];if(w=a[_],n.hasOwnProperty(_)&&(S!=null||w!=null))switch(_){case"type":u=S;break;case"name":l=S;break;case"checked":m=S;break;case"defaultChecked":x=S;break;case"value":c=S;break;case"defaultValue":r=S;break;case"children":case"dangerouslySetInnerHTML":if(S!=null)throw Error(f(137,t));break;default:S!==w&&ge(e,t,_,S,n,w)}}Ac(e,c,r,o,m,x,u,l);return;case"select":S=c=r=_=null;for(u in a)if(o=a[u],a.hasOwnProperty(u)&&o!=null)switch(u){case"value":break;case"multiple":S=o;default:n.hasOwnProperty(u)||ge(e,t,u,null,n,o)}for(l in n)if(u=n[l],o=a[l],n.hasOwnProperty(l)&&(u!=null||o!=null))switch(l){case"value":_=u;break;case"defaultValue":r=u;break;case"multiple":c=u;default:u!==o&&ge(e,t,l,u,n,o)}t=r,a=c,n=S,_!=null?hn(e,!!a,_,!1):!!n!=!!a&&(t!=null?hn(e,!!a,t,!0):hn(e,!!a,a?[]:"",!1));return;case"textarea":S=_=null;for(r in a)if(l=a[r],a.hasOwnProperty(r)&&l!=null&&!n.hasOwnProperty(r))switch(r){case"value":break;case"children":break;default:ge(e,t,r,null,n,l)}for(c in n)if(l=n[c],u=a[c],n.hasOwnProperty(c)&&(l!=null||u!=null))switch(c){case"value":_=l;break;case"defaultValue":S=l;break;case"children":break;case"dangerouslySetInnerHTML":if(l!=null)throw Error(f(91));break;default:l!==u&&ge(e,t,c,l,n,u)}Rs(e,_,S);return;case"option":for(var k in a)if(_=a[k],a.hasOwnProperty(k)&&_!=null&&!n.hasOwnProperty(k))switch(k){case"selected":e.selected=!1;break;default:ge(e,t,k,null,n,_)}for(o in n)if(_=n[o],S=a[o],n.hasOwnProperty(o)&&_!==S&&(_!=null||S!=null))switch(o){case"selected":e.selected=_&&typeof _!="function"&&typeof _!="symbol";break;default:ge(e,t,o,_,n,S)}return;case"img":case"link":case"area":case"base":case"br":case"col":case"embed":case"hr":case"keygen":case"meta":case"param":case"source":case"track":case"wbr":case"menuitem":for(var V in a)_=a[V],a.hasOwnProperty(V)&&_!=null&&!n.hasOwnProperty(V)&&ge(e,t,V,null,n,_);for(m in n)if(_=n[m],S=a[m],n.hasOwnProperty(m)&&_!==S&&(_!=null||S!=null))switch(m){case"children":case"dangerouslySetInnerHTML":if(_!=null)throw Error(f(137,t));break;default:ge(e,t,m,_,n,S)}return;default:if(Nc(t)){for(var Oe in a)_=a[Oe],a.hasOwnProperty(Oe)&&_!==void 0&&!n.hasOwnProperty(Oe)&&fr(e,t,Oe,void 0,n,_);for(x in n)_=n[x],S=a[x],!n.hasOwnProperty(x)||_===S||_===void 0&&S===void 0||fr(e,t,x,_,n,S);return}}for(var p in a)_=a[p],a.hasOwnProperty(p)&&_!=null&&!n.hasOwnProperty(p)&&ge(e,t,p,null,n,_);for(w in n)_=n[w],S=a[w],!n.hasOwnProperty(w)||_===S||_==null&&S==null||ge(e,t,w,_,n,S)}var dr=null,hr=null;function Vu(e){return e.nodeType===9?e:e.ownerDocument}function Ad(e){switch(e){case"http://www.w3.org/2000/svg":return 1;case"http://www.w3.org/1998/Math/MathML":return 2;default:return 0}}function wd(e,t){if(e===0)switch(t){case"svg":return 1;case"math":return 2;default:return 0}return e===1&&t==="foreignObject"?0:e}function mr(e,t){return e==="textarea"||e==="noscript"||typeof t.children=="string"||typeof t.children=="number"||typeof t.children=="bigint"||typeof t.dangerouslySetInnerHTML=="object"&&t.dangerouslySetInnerHTML!==null&&t.dangerouslySetInnerHTML.__html!=null}var vr=null;function Fv(){var e=window.event;return e&&e.type==="popstate"?e===vr?!1:(vr=e,!0):(vr=null,!1)}var Nd=typeof setTimeout=="function"?setTimeout:void 0,Pv=typeof clearTimeout=="function"?clearTimeout:void 0,zd=typeof Promise=="function"?Promise:void 0,Iv=typeof queueMicrotask=="function"?queueMicrotask:typeof zd<"u"?function(e){return zd.resolve(null).then(e).catch(e0)}:Nd;function e0(e){setTimeout(function(){throw e})}function pr(e,t){var a=t,n=0;do{var l=a.nextSibling;if(e.removeChild(a),l&&l.nodeType===8)if(a=l.data,a==="/$"){if(n===0){e.removeChild(l),Zl(t);return}n--}else a!=="$"&&a!=="$?"&&a!=="$!"||n++;a=l}while(a);Zl(t)}function gr(e){var t=e.firstChild;for(t&&t.nodeType===10&&(t=t.nextSibling);t;){var a=t;switch(t=t.nextSibling,a.nodeName){case"HTML":case"HEAD":case"BODY":gr(a),Ec(a);continue;case"SCRIPT":case"STYLE":continue;case"LINK":if(a.rel.toLowerCase()==="stylesheet")continue}e.removeChild(a)}}function t0(e,t,a,n){for(;e.nodeType===1;){var l=a;if(e.nodeName.toLowerCase()!==t.toLowerCase()){if(!n&&(e.nodeName!=="INPUT"||e.type!=="hidden"))break}else if(n){if(!e[In])switch(t){case"meta":if(!e.hasAttribute("itemprop"))break;return e;case"link":if(u=e.getAttribute("rel"),u==="stylesheet"&&e.hasAttribute("data-precedence"))break;if(u!==l.rel||e.getAttribute("href")!==(l.href==null?null:l.href)||e.getAttribute("crossorigin")!==(l.crossOrigin==null?null:l.crossOrigin)||e.getAttribute("title")!==(l.title==null?null:l.title))break;return e;case"style":if(e.hasAttribute("data-precedence"))break;return e;case"script":if(u=e.getAttribute("src"),(u!==(l.src==null?null:l.src)||e.getAttribute("type")!==(l.type==null?null:l.type)||e.getAttribute("crossorigin")!==(l.crossOrigin==null?null:l.crossOrigin))&&u&&e.hasAttribute("async")&&!e.hasAttribute("itemprop"))break;return e;default:return e}}else if(t==="input"&&e.type==="hidden"){var u=l.name==null?null:""+l.name;if(l.type==="hidden"&&e.getAttribute("name")===u)return e}else return e;if(e=kt(e.nextSibling),e===null)break}return null}function a0(e,t,a){if(t==="")return null;for(;e.nodeType!==3;)if((e.nodeType!==1||e.nodeName!=="INPUT"||e.type!=="hidden")&&!a||(e=kt(e.nextSibling),e===null))return null;return e}function kt(e){for(;e!=null;e=e.nextSibling){var t=e.nodeType;if(t===1||t===3)break;if(t===8){if(t=e.data,t==="$"||t==="$!"||t==="$?"||t==="F!"||t==="F")break;if(t==="/$")return null}}return e}function Rd(e){e=e.previousSibling;for(var t=0;e;){if(e.nodeType===8){var a=e.data;if(a==="$"||a==="$!"||a==="$?"){if(t===0)return e;t--}else a==="/$"&&t++}e=e.previousSibling}return null}function Od(e,t,a){switch(t=Vu(a),e){case"html":if(e=t.documentElement,!e)throw Error(f(452));return e;case"head":if(e=t.head,!e)throw Error(f(453));return e;case"body":if(e=t.body,!e)throw Error(f(454));return e;default:throw Error(f(451))}}var Mt=new Map,Md=new Set;function Ku(e){return typeof e.getRootNode=="function"?e.getRootNode():e.ownerDocument}var ra=j.d;j.d={f:n0,r:l0,D:u0,C:c0,L:i0,m:r0,X:o0,S:s0,M:f0};function n0(){var e=ra.f(),t=qu();return e||t}function l0(e){var t=on(e);t!==null&&t.tag===5&&t.type==="form"?nf(t):ra.r(e)}var Gn=typeof document>"u"?null:document;function jd(e,t,a){var n=Gn;if(n&&typeof t=="string"&&t){var l=St(t);l='link[rel="'+e+'"][href="'+l+'"]',typeof a=="string"&&(l+='[crossorigin="'+a+'"]'),Md.has(l)||(Md.add(l),e={rel:e,crossOrigin:a,href:t},n.querySelector(l)===null&&(t=n.createElement("link"),Pe(t,"link",e),Ze(t),n.head.appendChild(t)))}}function u0(e){ra.D(e),jd("dns-prefetch",e,null)}function c0(e,t){ra.C(e,t),jd("preconnect",e,t)}function i0(e,t,a){ra.L(e,t,a);var n=Gn;if(n&&e&&t){var l='link[rel="preload"][as="'+St(t)+'"]';t==="image"&&a&&a.imageSrcSet?(l+='[imagesrcset="'+St(a.imageSrcSet)+'"]',typeof a.imageSizes=="string"&&(l+='[imagesizes="'+St(a.imageSizes)+'"]')):l+='[href="'+St(e)+'"]';var u=l;switch(t){case"style":u=Ln(e);break;case"script":u=Xn(e)}Mt.has(u)||(e=P({rel:"preload",href:t==="image"&&a&&a.imageSrcSet?void 0:e,as:t},a),Mt.set(u,e),n.querySelector(l)!==null||t==="style"&&n.querySelector(Bl(u))||t==="script"&&n.querySelector(ql(u))||(t=n.createElement("link"),Pe(t,"link",e),Ze(t),n.head.appendChild(t)))}}function r0(e,t){ra.m(e,t);var a=Gn;if(a&&e){var n=t&&typeof t.as=="string"?t.as:"script",l='link[rel="modulepreload"][as="'+St(n)+'"][href="'+St(e)+'"]',u=l;switch(n){case"audioworklet":case"paintworklet":case"serviceworker":case"sharedworker":case"worker":case"script":u=Xn(e)}if(!Mt.has(u)&&(e=P({rel:"modulepreload",href:e},t),Mt.set(u,e),a.querySelector(l)===null)){switch(n){case"audioworklet":case"paintworklet":case"serviceworker":case"sharedworker":case"worker":case"script":if(a.querySelector(ql(u)))return}n=a.createElement("link"),Pe(n,"link",e),Ze(n),a.head.appendChild(n)}}}function s0(e,t,a){ra.S(e,t,a);var n=Gn;if(n&&e){var l=fn(n).hoistableStyles,u=Ln(e);t=t||"default";var c=l.get(u);if(!c){var r={loading:0,preload:null};if(c=n.querySelector(Bl(u)))r.loading=5;else{e=P({rel:"stylesheet",href:e,"data-precedence":t},a),(a=Mt.get(u))&&_r(e,a);var o=c=n.createElement("link");Ze(o),Pe(o,"link",e),o._p=new Promise(function(m,x){o.onload=m,o.onerror=x}),o.addEventListener("load",function(){r.loading|=1}),o.addEventListener("error",function(){r.loading|=2}),r.loading|=4,Ju(c,t,n)}c={type:"stylesheet",instance:c,count:1,state:r},l.set(u,c)}}}function o0(e,t){ra.X(e,t);var a=Gn;if(a&&e){var n=fn(a).hoistableScripts,l=Xn(e),u=n.get(l);u||(u=a.querySelector(ql(l)),u||(e=P({src:e,async:!0},t),(t=Mt.get(l))&&br(e,t),u=a.createElement("script"),Ze(u),Pe(u,"link",e),a.head.appendChild(u)),u={type:"script",instance:u,count:1,state:null},n.set(l,u))}}function f0(e,t){ra.M(e,t);var a=Gn;if(a&&e){var n=fn(a).hoistableScripts,l=Xn(e),u=n.get(l);u||(u=a.querySelector(ql(l)),u||(e=P({src:e,async:!0,type:"module"},t),(t=Mt.get(l))&&br(e,t),u=a.createElement("script"),Ze(u),Pe(u,"link",e),a.head.appendChild(u)),u={type:"script",instance:u,count:1,state:null},n.set(l,u))}}function Dd(e,t,a,n){var l=(l=bt.current)?Ku(l):null;if(!l)throw Error(f(446));switch(e){case"meta":case"title":return null;case"style":return typeof a.precedence=="string"&&typeof a.href=="string"?(t=Ln(a.href),a=fn(l).hoistableStyles,n=a.get(t),n||(n={type:"style",instance:null,count:0,state:null},a.set(t,n)),n):{type:"void",instance:null,count:0,state:null};case"link":if(a.rel==="stylesheet"&&typeof a.href=="string"&&typeof a.precedence=="string"){e=Ln(a.href);var u=fn(l).hoistableStyles,c=u.get(e);if(c||(l=l.ownerDocument||l,c={type:"stylesheet",instance:null,count:0,state:{loading:0,preload:null}},u.set(e,c),(u=l.querySelector(Bl(e)))&&!u._p&&(c.instance=u,c.state.loading=5),Mt.has(e)||(a={rel:"preload",as:"style",href:a.href,crossOrigin:a.crossOrigin,integrity:a.integrity,media:a.media,hrefLang:a.hrefLang,referrerPolicy:a.referrerPolicy},Mt.set(e,a),u||d0(l,e,a,c.state))),t&&n===null)throw Error(f(528,""));return c}if(t&&n!==null)throw Error(f(529,""));return null;case"script":return t=a.async,a=a.src,typeof a=="string"&&t&&typeof t!="function"&&typeof t!="symbol"?(t=Xn(a),a=fn(l).hoistableScripts,n=a.get(t),n||(n={type:"script",instance:null,count:0,state:null},a.set(t,n)),n):{type:"void",instance:null,count:0,state:null};default:throw Error(f(444,e))}}function Ln(e){return'href="'+St(e)+'"'}function Bl(e){return'link[rel="stylesheet"]['+e+"]"}function Ud(e){return P({},e,{"data-precedence":e.precedence,precedence:null})}function d0(e,t,a,n){e.querySelector('link[rel="preload"][as="style"]['+t+"]")?n.loading=1:(t=e.createElement("link"),n.preload=t,t.addEventListener("load",function(){return n.loading|=1}),t.addEventListener("error",function(){return n.loading|=2}),Pe(t,"link",a),Ze(t),e.head.appendChild(t))}function Xn(e){return'[src="'+St(e)+'"]'}function ql(e){return"script[async]"+e}function kd(e,t,a){if(t.count++,t.instance===null)switch(t.type){case"style":var n=e.querySelector('style[data-href~="'+St(a.href)+'"]');if(n)return t.instance=n,Ze(n),n;var l=P({},a,{"data-href":a.href,"data-precedence":a.precedence,href:null,precedence:null});return n=(e.ownerDocument||e).createElement("style"),Ze(n),Pe(n,"style",l),Ju(n,a.precedence,e),t.instance=n;case"stylesheet":l=Ln(a.href);var u=e.querySelector(Bl(l));if(u)return t.state.loading|=4,t.instance=u,Ze(u),u;n=Ud(a),(l=Mt.get(l))&&_r(n,l),u=(e.ownerDocument||e).createElement("link"),Ze(u);var c=u;return c._p=new Promise(function(r,o){c.onload=r,c.onerror=o}),Pe(u,"link",n),t.state.loading|=4,Ju(u,a.precedence,e),t.instance=u;case"script":return u=Xn(a.src),(l=e.querySelector(ql(u)))?(t.instance=l,Ze(l),l):(n=a,(l=Mt.get(u))&&(n=P({},a),br(n,l)),e=e.ownerDocument||e,l=e.createElement("script"),Ze(l),Pe(l,"link",n),e.head.appendChild(l),t.instance=l);case"void":return null;default:throw Error(f(443,t.type))}else t.type==="stylesheet"&&(t.state.loading&4)===0&&(n=t.instance,t.state.loading|=4,Ju(n,a.precedence,e));return t.instance}function Ju(e,t,a){for(var n=a.querySelectorAll('link[rel="stylesheet"][data-precedence],style[data-precedence]'),l=n.length?n[n.length-1]:null,u=l,c=0;c<n.length;c++){var r=n[c];if(r.dataset.precedence===t)u=r;else if(u!==l)break}u?u.parentNode.insertBefore(e,u.nextSibling):(t=a.nodeType===9?a.head:a,t.insertBefore(e,t.firstChild))}function _r(e,t){e.crossOrigin==null&&(e.crossOrigin=t.crossOrigin),e.referrerPolicy==null&&(e.referrerPolicy=t.referrerPolicy),e.title==null&&(e.title=t.title)}function br(e,t){e.crossOrigin==null&&(e.crossOrigin=t.crossOrigin),e.referrerPolicy==null&&(e.referrerPolicy=t.referrerPolicy),e.integrity==null&&(e.integrity=t.integrity)}var $u=null;function Cd(e,t,a){if($u===null){var n=new Map,l=$u=new Map;l.set(a,n)}else l=$u,n=l.get(a),n||(n=new Map,l.set(a,n));if(n.has(e))return n;for(n.set(e,null),a=a.getElementsByTagName(e),l=0;l<a.length;l++){var u=a[l];if(!(u[In]||u[nt]||e==="link"&&u.getAttribute("rel")==="stylesheet")&&u.namespaceURI!=="http://www.w3.org/2000/svg"){var c=u.getAttribute(t)||"";c=e+c;var r=n.get(c);r?r.push(u):n.set(c,[u])}}return n}function Hd(e,t,a){e=e.ownerDocument||e,e.head.insertBefore(a,t==="title"?e.querySelector("head > title"):null)}function h0(e,t,a){if(a===1||t.itemProp!=null)return!1;switch(e){case"meta":case"title":return!0;case"style":if(typeof t.precedence!="string"||typeof t.href!="string"||t.href==="")break;return!0;case"link":if(typeof t.rel!="string"||typeof t.href!="string"||t.href===""||t.onLoad||t.onError)break;switch(t.rel){case"stylesheet":return e=t.disabled,typeof t.precedence=="string"&&e==null;default:return!0}case"script":if(t.async&&typeof t.async!="function"&&typeof t.async!="symbol"&&!t.onLoad&&!t.onError&&t.src&&typeof t.src=="string")return!0}return!1}function Bd(e){return!(e.type==="stylesheet"&&(e.state.loading&3)===0)}var Yl=null;function m0(){}function v0(e,t,a){if(Yl===null)throw Error(f(475));var n=Yl;if(t.type==="stylesheet"&&(typeof a.media!="string"||matchMedia(a.media).matches!==!1)&&(t.state.loading&4)===0){if(t.instance===null){var l=Ln(a.href),u=e.querySelector(Bl(l));if(u){e=u._p,e!==null&&typeof e=="object"&&typeof e.then=="function"&&(n.count++,n=Wu.bind(n),e.then(n,n)),t.state.loading|=4,t.instance=u,Ze(u);return}u=e.ownerDocument||e,a=Ud(a),(l=Mt.get(l))&&_r(a,l),u=u.createElement("link"),Ze(u);var c=u;c._p=new Promise(function(r,o){c.onload=r,c.onerror=o}),Pe(u,"link",a),t.instance=u}n.stylesheets===null&&(n.stylesheets=new Map),n.stylesheets.set(t,e),(e=t.state.preload)&&(t.state.loading&3)===0&&(n.count++,t=Wu.bind(n),e.addEventListener("load",t),e.addEventListener("error",t))}}function p0(){if(Yl===null)throw Error(f(475));var e=Yl;return e.stylesheets&&e.count===0&&yr(e,e.stylesheets),0<e.count?function(t){var a=setTimeout(function(){if(e.stylesheets&&yr(e,e.stylesheets),e.unsuspend){var n=e.unsuspend;e.unsuspend=null,n()}},6e4);return e.unsuspend=t,function(){e.unsuspend=null,clearTimeout(a)}}:null}function Wu(){if(this.count--,this.count===0){if(this.stylesheets)yr(this,this.stylesheets);else if(this.unsuspend){var e=this.unsuspend;this.unsuspend=null,e()}}}var Fu=null;function yr(e,t){e.stylesheets=null,e.unsuspend!==null&&(e.count++,Fu=new Map,t.forEach(g0,e),Fu=null,Wu.call(e))}function g0(e,t){if(!(t.state.loading&4)){var a=Fu.get(e);if(a)var n=a.get(null);else{a=new Map,Fu.set(e,a);for(var l=e.querySelectorAll("link[data-precedence],style[data-precedence]"),u=0;u<l.length;u++){var c=l[u];(c.nodeName==="LINK"||c.getAttribute("media")!=="not all")&&(a.set(c.dataset.precedence,c),n=c)}n&&a.set(null,n)}l=t.instance,c=l.getAttribute("data-precedence"),u=a.get(c)||n,u===n&&a.set(null,l),a.set(c,l),this.count++,n=Wu.bind(this),l.addEventListener("load",n),l.addEventListener("error",n),u?u.parentNode.insertBefore(l,u.nextSibling):(e=e.nodeType===9?e.head:e,e.insertBefore(l,e.firstChild)),t.state.loading|=4}}var Gl={$$typeof:ue,Provider:null,Consumer:null,_currentValue:ne,_currentValue2:ne,_threadCount:0};function _0(e,t,a,n,l,u,c,r){this.tag=1,this.containerInfo=e,this.finishedWork=this.pingCache=this.current=this.pendingChildren=null,this.timeoutHandle=-1,this.callbackNode=this.next=this.pendingContext=this.context=this.cancelPendingCommit=null,this.callbackPriority=0,this.expirationTimes=xc(-1),this.entangledLanes=this.shellSuspendCounter=this.errorRecoveryDisabledLanes=this.finishedLanes=this.expiredLanes=this.warmLanes=this.pingedLanes=this.suspendedLanes=this.pendingLanes=0,this.entanglements=xc(0),this.hiddenUpdates=xc(null),this.identifierPrefix=n,this.onUncaughtError=l,this.onCaughtError=u,this.onRecoverableError=c,this.pooledCache=null,this.pooledCacheLanes=0,this.formState=r,this.incompleteTransitions=new Map}function qd(e,t,a,n,l,u,c,r,o,m,x,w){return e=new _0(e,t,a,c,r,o,m,w),t=1,u===!0&&(t|=24),u=Rt(3,null,null,t),e.current=u,u.stateNode=e,t=Pc(),t.refCount++,e.pooledCache=t,t.refCount++,u.memoizedState={element:n,isDehydrated:a,cache:t},ji(u),e}function Yd(e){return e?(e=Sn,e):Sn}function Gd(e,t,a,n,l,u){l=Yd(l),n.context===null?n.context=l:n.pendingContext=l,n=xa(t),n.payload={element:a},u=u===void 0?null:u,u!==null&&(n.callback=u),a=Ta(e,n,t),a!==null&&(ct(a,e,t),El(a,e,t))}function Ld(e,t){if(e=e.memoizedState,e!==null&&e.dehydrated!==null){var a=e.retryLane;e.retryLane=a!==0&&a<t?a:t}}function Sr(e,t){Ld(e,t),(e=e.alternate)&&Ld(e,t)}function Xd(e){if(e.tag===13){var t=va(e,67108864);t!==null&&ct(t,e,67108864),Sr(e,67108864)}}var Pu=!0;function b0(e,t,a,n){var l=H.T;H.T=null;var u=j.p;try{j.p=2,xr(e,t,a,n)}finally{j.p=u,H.T=l}}function y0(e,t,a,n){var l=H.T;H.T=null;var u=j.p;try{j.p=8,xr(e,t,a,n)}finally{j.p=u,H.T=l}}function xr(e,t,a,n){if(Pu){var l=Tr(n);if(l===null)or(e,t,n,Iu,a),Zd(e,n);else if(x0(l,e,t,a,n))n.stopPropagation();else if(Zd(e,n),t&4&&-1<S0.indexOf(e)){for(;l!==null;){var u=on(l);if(u!==null)switch(u.tag){case 3:if(u=u.stateNode,u.current.memoizedState.isDehydrated){var c=Ha(u.pendingLanes);if(c!==0){var r=u;for(r.pendingLanes|=2,r.entangledLanes|=2;c;){var o=1<<31-ht(c);r.entanglements[1]|=o,c&=~o}Gt(u),(we&6)===0&&(Cu=E()+500,kl(0))}}break;case 13:r=va(u,2),r!==null&&ct(r,u,2),qu(),Sr(u,2)}if(u=Tr(n),u===null&&or(e,t,n,Iu,a),u===l)break;l=u}l!==null&&n.stopPropagation()}else or(e,t,n,null,a)}}function Tr(e){return e=Rc(e),Er(e)}var Iu=null;function Er(e){if(Iu=null,e=Ba(e),e!==null){var t=A(e);if(t===null)e=null;else{var a=t.tag;if(a===13){if(e=G(t),e!==null)return e;e=null}else if(a===3){if(t.stateNode.current.memoizedState.isDehydrated)return t.tag===3?t.stateNode.containerInfo:null;e=null}else t!==e&&(e=null)}}return Iu=e,null}function Qd(e){switch(e){case"beforetoggle":case"cancel":case"click":case"close":case"contextmenu":case"copy":case"cut":case"auxclick":case"dblclick":case"dragend":case"dragstart":case"drop":case"focusin":case"focusout":case"input":case"invalid":case"keydown":case"keypress":case"keyup":case"mousedown":case"mouseup":case"paste":case"pause":case"play":case"pointercancel":case"pointerdown":case"pointerup":case"ratechange":case"reset":case"resize":case"seeked":case"submit":case"toggle":case"touchcancel":case"touchend":case"touchstart":case"volumechange":case"change":case"selectionchange":case"textInput":case"compositionstart":case"compositionend":case"compositionupdate":case"beforeblur":case"afterblur":case"beforeinput":case"blur":case"fullscreenchange":case"focus":case"hashchange":case"popstate":case"select":case"selectstart":return 2;case"drag":case"dragenter":case"dragexit":case"dragleave":case"dragover":case"mousemove":case"mouseout":case"mouseover":case"pointermove":case"pointerout":case"pointerover":case"scroll":case"touchmove":case"wheel":case"mouseenter":case"mouseleave":case"pointerenter":case"pointerleave":return 8;case"message":switch(I()){case Be:return 2;case tt:return 8;case at:case $n:return 32;case ms:return 268435456;default:return 32}default:return 32}}var Ar=!1,Oa=null,Ma=null,ja=null,Ll=new Map,Xl=new Map,Da=[],S0="mousedown mouseup touchcancel touchend touchstart auxclick dblclick pointercancel pointerdown pointerup dragend dragstart drop compositionend compositionstart keydown keypress keyup input textInput copy cut paste click change contextmenu reset".split(" ");function Zd(e,t){switch(e){case"focusin":case"focusout":Oa=null;break;case"dragenter":case"dragleave":Ma=null;break;case"mouseover":case"mouseout":ja=null;break;case"pointerover":case"pointerout":Ll.delete(t.pointerId);break;case"gotpointercapture":case"lostpointercapture":Xl.delete(t.pointerId)}}function Ql(e,t,a,n,l,u){return e===null||e.nativeEvent!==u?(e={blockedOn:t,domEventName:a,eventSystemFlags:n,nativeEvent:u,targetContainers:[l]},t!==null&&(t=on(t),t!==null&&Xd(t)),e):(e.eventSystemFlags|=n,t=e.targetContainers,l!==null&&t.indexOf(l)===-1&&t.push(l),e)}function x0(e,t,a,n,l){switch(t){case"focusin":return Oa=Ql(Oa,e,t,a,n,l),!0;case"dragenter":return Ma=Ql(Ma,e,t,a,n,l),!0;case"mouseover":return ja=Ql(ja,e,t,a,n,l),!0;case"pointerover":var u=l.pointerId;return Ll.set(u,Ql(Ll.get(u)||null,e,t,a,n,l)),!0;case"gotpointercapture":return u=l.pointerId,Xl.set(u,Ql(Xl.get(u)||null,e,t,a,n,l)),!0}return!1}function Vd(e){var t=Ba(e.target);if(t!==null){var a=A(t);if(a!==null){if(t=a.tag,t===13){if(t=G(a),t!==null){e.blockedOn=t,pm(e.priority,function(){if(a.tag===13){var n=_t(),l=va(a,n);l!==null&&ct(l,a,n),Sr(a,n)}});return}}else if(t===3&&a.stateNode.current.memoizedState.isDehydrated){e.blockedOn=a.tag===3?a.stateNode.containerInfo:null;return}}}e.blockedOn=null}function ec(e){if(e.blockedOn!==null)return!1;for(var t=e.targetContainers;0<t.length;){var a=Tr(e.nativeEvent);if(a===null){a=e.nativeEvent;var n=new a.constructor(a.type,a);zc=n,a.target.dispatchEvent(n),zc=null}else return t=on(a),t!==null&&Xd(t),e.blockedOn=a,!1;t.shift()}return!0}function Kd(e,t,a){ec(e)&&a.delete(t)}function T0(){Ar=!1,Oa!==null&&ec(Oa)&&(Oa=null),Ma!==null&&ec(Ma)&&(Ma=null),ja!==null&&ec(ja)&&(ja=null),Ll.forEach(Kd),Xl.forEach(Kd)}function tc(e,t){e.blockedOn===t&&(e.blockedOn=null,Ar||(Ar=!0,i.unstable_scheduleCallback(i.unstable_NormalPriority,T0)))}var ac=null;function Jd(e){ac!==e&&(ac=e,i.unstable_scheduleCallback(i.unstable_NormalPriority,function(){ac===e&&(ac=null);for(var t=0;t<e.length;t+=3){var a=e[t],n=e[t+1],l=e[t+2];if(typeof n!="function"){if(Er(n||a)===null)continue;break}var u=on(a);u!==null&&(e.splice(t,3),t-=3,mi(u,{pending:!0,data:l,method:a.method,action:n},n,l))}}))}function Zl(e){function t(o){return tc(o,e)}Oa!==null&&tc(Oa,e),Ma!==null&&tc(Ma,e),ja!==null&&tc(ja,e),Ll.forEach(t),Xl.forEach(t);for(var a=0;a<Da.length;a++){var n=Da[a];n.blockedOn===e&&(n.blockedOn=null)}for(;0<Da.length&&(a=Da[0],a.blockedOn===null);)Vd(a),a.blockedOn===null&&Da.shift();if(a=(e.ownerDocument||e).$$reactFormReplay,a!=null)for(n=0;n<a.length;n+=3){var l=a[n],u=a[n+1],c=l[rt]||null;if(typeof u=="function")c||Jd(a);else if(c){var r=null;if(u&&u.hasAttribute("formAction")){if(l=u,c=u[rt]||null)r=c.formAction;else if(Er(l)!==null)continue}else r=c.action;typeof r=="function"?a[n+1]=r:(a.splice(n,3),n-=3),Jd(a)}}}function wr(e){this._internalRoot=e}nc.prototype.render=wr.prototype.render=function(e){var t=this._internalRoot;if(t===null)throw Error(f(409));var a=t.current,n=_t();Gd(a,n,e,t,null,null)},nc.prototype.unmount=wr.prototype.unmount=function(){var e=this._internalRoot;if(e!==null){this._internalRoot=null;var t=e.containerInfo;e.tag===0&&Bn(),Gd(e.current,2,null,e,null,null),qu(),t[sn]=null}};function nc(e){this._internalRoot=e}nc.prototype.unstable_scheduleHydration=function(e){if(e){var t=ys();e={blockedOn:null,target:e,priority:t};for(var a=0;a<Da.length&&t!==0&&t<Da[a].priority;a++);Da.splice(a,0,e),a===0&&Vd(e)}};var $d=v.version;if($d!=="19.0.0")throw Error(f(527,$d,"19.0.0"));j.findDOMNode=function(e){var t=e._reactInternals;if(t===void 0)throw typeof e.render=="function"?Error(f(188)):(e=Object.keys(e).join(","),Error(f(268,e)));return e=N(t),e=e!==null?B(e):null,e=e===null?null:e.stateNode,e};var E0={bundleType:0,version:"19.0.0",rendererPackageName:"react-dom",currentDispatcherRef:H,findFiberByHostInstance:Ba,reconcilerVersion:"19.0.0"};if(typeof __REACT_DEVTOOLS_GLOBAL_HOOK__<"u"){var lc=__REACT_DEVTOOLS_GLOBAL_HOOK__;if(!lc.isDisabled&&lc.supportsFiber)try{Wn=lc.inject(E0),dt=lc}catch{}}return Zn.createRoot=function(e,t){if(!z(e))throw Error(f(299));var a=!1,n="",l=df,u=hf,c=mf,r=null;return t!=null&&(t.unstable_strictMode===!0&&(a=!0),t.identifierPrefix!==void 0&&(n=t.identifierPrefix),t.onUncaughtError!==void 0&&(l=t.onUncaughtError),t.onCaughtError!==void 0&&(u=t.onCaughtError),t.onRecoverableError!==void 0&&(c=t.onRecoverableError),t.unstable_transitionCallbacks!==void 0&&(r=t.unstable_transitionCallbacks)),t=qd(e,1,!1,null,null,a,n,l,u,c,r,null),e[sn]=t.current,sr(e.nodeType===8?e.parentNode:e),new wr(t)},Zn.hydrateRoot=function(e,t,a){if(!z(e))throw Error(f(299));var n=!1,l="",u=df,c=hf,r=mf,o=null,m=null;return a!=null&&(a.unstable_strictMode===!0&&(n=!0),a.identifierPrefix!==void 0&&(l=a.identifierPrefix),a.onUncaughtError!==void 0&&(u=a.onUncaughtError),a.onCaughtError!==void 0&&(c=a.onCaughtError),a.onRecoverableError!==void 0&&(r=a.onRecoverableError),a.unstable_transitionCallbacks!==void 0&&(o=a.unstable_transitionCallbacks),a.formState!==void 0&&(m=a.formState)),t=qd(e,1,!0,t,a??null,n,l,u,c,r,o,m),t.context=Yd(null),a=t.current,n=_t(),l=xa(n),l.callback=null,Ta(a,l,n),t.current.lanes=n,Pn(t,n),Gt(t),e[sn]=t.current,sr(e),new nc(t)},Zn.version="19.0.0",Zn}var Cr;function lh(){if(Cr)return cc.exports;Cr=1;function i(){if(!(typeof __REACT_DEVTOOLS_GLOBAL_HOOK__>"u"||typeof __REACT_DEVTOOLS_GLOBAL_HOOK__.checkDCE!="function"))try{__REACT_DEVTOOLS_GLOBAL_HOOK__.checkDCE(i)}catch(v){console.error(v)}}return i(),cc.exports=nh(),cc.exports}var uh=lh();const ch=`/* ==========================================================================\r
   CA Unpacker — React layer design tokens\r
   --------------------------------------------------------------------------\r
   Everything in this file lives on \`.cu-root\`. Nothing is declared on :root\r
   and no selector reaches outside a \`.cu-root\` subtree, so mounting a React\r
   screen next to the legacy pages cannot restyle the legacy pages.\r
\r
   Value sources, in priority order:\r
\r
   1. The live shell. \`apps/ui/skin/studio.css\` re-points --color-text,\r
      --surface-card, --color-primary and friends per theme. Every --cu-*\r
      token below reads the host variable first, so a React screen inherits\r
      whatever theme the practice desk is currently in and never fights it.\r
   2. DESIGN.md, as the documented fallback when there is no shell (the\r
      standalone demo, a browser, a test). Light values come from the light\r
      parity set, dark values from the canonical frontmatter.\r
\r
   Rules carried over from DESIGN.md:\r
   - one signal colour (cobalt) for action and selection, never for meaning;\r
   - amber for "a human must look", green/red for state only;\r
   - hairlines and tonal steps for structure, no shadow for depth;\r
   - 6px radius ceiling; 11px type floor; figures are mono and tabular;\r
   - two font families, no third face, no glyph icon font.\r
\r
   One deliberate deviation, recorded so it is not mistaken for drift: the\r
   light-theme \`ok\` ink is #177a33, not DESIGN.md's #1a7f37. The documented\r
   green measures 4.49:1 against the ok wash (#e7f4ec) — one hundredth under\r
   AA at 11px — while one step darker measures 4.80:1. scripts/contrast.mjs\r
   fails the build on any pair below 4.5:1, so the shift is enforced, not\r
   remembered.\r
   ========================================================================== */\r
\r
.cu-root {\r
  /* ---- type families ---------------------------------------------------- */\r
  --cu-font-ui: var(\r
    --font-sans,\r
    "Segoe UI Variable Text",\r
    "Segoe UI Variable",\r
    "Segoe UI",\r
    system-ui,\r
    sans-serif\r
  );\r
  --cu-font-figure: var(\r
    --font-mono,\r
    "Cascadia Mono",\r
    "Spline Sans Mono",\r
    Consolas,\r
    ui-monospace,\r
    monospace\r
  );\r
\r
  /* ---- type scale (11px floor, 13px body) ------------------------------- */\r
  --cu-text-display: 17px;\r
  --cu-leading-display: 1.2;\r
  --cu-track-display: -0.015em;\r
  --cu-text-headline: 13px;\r
  --cu-leading-headline: 1.3;\r
  --cu-text-title: 12px;\r
  --cu-leading-title: 1.4;\r
  --cu-text-body: 13px;\r
  --cu-leading-body: 1.45;\r
  --cu-text-label: 11px;\r
  --cu-leading-label: 1.4;\r
  --cu-text-figure: 13px;\r
\r
  /* ---- spacing scale --------------------------------------------------- */\r
  --cu-space-1: 2px;\r
  --cu-space-2: 6px;\r
  --cu-space-3: 8px;\r
  --cu-space-4: 10px;\r
  --cu-space-5: 12px;\r
  --cu-space-6: 14px;\r
  --cu-space-7: 16px;\r
  --cu-space-8: 18px;\r
  --cu-space-9: 20px;\r
  --cu-space-10: 22px;\r
  --cu-space-11: 28px;\r
  --cu-space-12: 32px;\r
\r
  /* ---- shape ----------------------------------------------------------- */\r
  --cu-radius-xs: 2px;\r
  --cu-radius-sm: 3px;\r
  --cu-radius-md: 4px;\r
  --cu-radius-lg: 6px; /* ceiling */\r
\r
  /* ---- control heights (system constants, not per-view choices) -------- */\r
  --cu-control-h: 34px;\r
  --cu-control-h-compact: 28px;\r
  --cu-row-h: 42px;\r
\r
  /* ---- colour: inherits the shell, falls back to DESIGN.md light -------- */\r
  --cu-ground: var(--surface-card, #fffdf8);\r
  --cu-surface: var(--color-surface, #ffffff);\r
  --cu-surface-2: var(--surface-head, #f3efe5);\r
  --cu-surface-3: var(--surface-hover, #f7f3e9);\r
\r
  --cu-ink: var(--color-text, #1c2a3a);\r
  --cu-ink-2: var(--color-text-secondary, #5b6b7c);\r
  --cu-ink-3: var(--color-text-muted, #5f6c78);\r
\r
  --cu-border: var(--color-border, rgba(28, 42, 58, 0.14));\r
  --cu-border-strong: var(--color-border-strong, rgba(28, 42, 58, 0.24));\r
\r
  --cu-accent: var(--color-primary, #2a5bd7);\r
  --cu-accent-hover: var(--color-primary-hover, #2450c2);\r
  --cu-accent-ink: var(--color-on-primary, #ffffff);\r
  --cu-accent-wash: var(--studio-signal-wash, rgba(42, 91, 215, 0.1));\r
\r
  --cu-ok: var(--color-success, #177a33);\r
  --cu-ok-wash: var(--wash-ok, #e7f4ec);\r
  --cu-warn: var(--color-warning, #8a5a12);\r
  --cu-warn-wash: var(--wash-warn, #fff0dd);\r
  --cu-bad: var(--color-error, #b3261e);\r
  --cu-bad-wash: var(--wash-bad, #fbe9e9);\r
\r
  --cu-focus: var(--color-focus, #2a5bd7);\r
  --cu-focus-ring: var(--color-focus-ring, rgba(42, 91, 215, 0.32));\r
\r
  /* document ground: a source or an export never wears panel chrome */\r
  --cu-paper: var(--paper, #e9ebed);\r
  --cu-paper-ink: #22262b;\r
  --cu-paper-rule: rgba(34, 38, 43, 0.16);\r
\r
  color: var(--cu-ink);\r
  background: var(--cu-ground);\r
  font-family: var(--cu-font-ui);\r
  font-size: var(--cu-text-body);\r
  line-height: var(--cu-leading-body);\r
  -webkit-font-smoothing: antialiased;\r
}\r
\r
/* --------------------------------------------------------------------------\r
   Forced light. Used by the demo's theme switch, and available if a React\r
   screen ever has to sit on a light sheet inside a dark shell.\r
   -------------------------------------------------------------------------- */\r
.cu-root[data-cu-theme="light"] {\r
  --cu-ground: #fffdf8;\r
  --cu-surface: #ffffff;\r
  --cu-surface-2: #f3efe5;\r
  --cu-surface-3: #f7f3e9;\r
\r
  --cu-ink: #1c2a3a;\r
  --cu-ink-2: #5b6b7c;\r
  --cu-ink-3: #5f6c78;\r
\r
  --cu-border: rgba(28, 42, 58, 0.14);\r
  --cu-border-strong: rgba(28, 42, 58, 0.24);\r
\r
  --cu-accent: #2a5bd7;\r
  --cu-accent-hover: #2450c2;\r
  --cu-accent-ink: #ffffff;\r
  --cu-accent-wash: rgba(42, 91, 215, 0.1);\r
\r
  --cu-ok: #177a33;\r
  --cu-ok-wash: #e7f4ec;\r
  --cu-warn: #8a5a12;\r
  --cu-warn-wash: #fff0dd;\r
  --cu-bad: #b3261e;\r
  --cu-bad-wash: #fbe9e9;\r
\r
  --cu-focus: #2a5bd7;\r
  --cu-focus-ring: rgba(42, 91, 215, 0.32);\r
\r
  --cu-paper: #e9ebed;\r
  --cu-paper-ink: #22262b;\r
  --cu-paper-rule: rgba(34, 38, 43, 0.16);\r
\r
  color-scheme: light;\r
}\r
\r
/* --------------------------------------------------------------------------\r
   Forced dark. DESIGN.md frontmatter, verbatim.\r
   -------------------------------------------------------------------------- */\r
.cu-root[data-cu-theme="dark"] {\r
  --cu-ground: #0b0d0f;\r
  --cu-surface: #111417;\r
  --cu-surface-2: #171b1f;\r
  --cu-surface-3: #1c2126;\r
\r
  --cu-ink: #eceef1;\r
  --cu-ink-2: #98a2ad;\r
  --cu-ink-3: #7c8794;\r
\r
  --cu-border: rgba(255, 255, 255, 0.08);\r
  --cu-border-strong: rgba(255, 255, 255, 0.14);\r
\r
  --cu-accent: #4c7dff;\r
  --cu-accent-hover: #6b93ff;\r
  --cu-accent-ink: #0b0d0f;\r
  --cu-accent-wash: rgba(76, 125, 255, 0.14);\r
\r
  --cu-ok: #3fb950;\r
  --cu-ok-wash: rgba(63, 185, 80, 0.14);\r
  --cu-warn: #e0a33e;\r
  --cu-warn-wash: rgba(224, 163, 62, 0.14);\r
  --cu-bad: #f85149;\r
  --cu-bad-wash: rgba(248, 81, 73, 0.14);\r
\r
  --cu-focus: #4c7dff;\r
  --cu-focus-ring: rgba(76, 125, 255, 0.4);\r
\r
  --cu-paper: #e9ebed;\r
  --cu-paper-ink: #22262b;\r
  --cu-paper-rule: rgba(34, 38, 43, 0.16);\r
\r
  color-scheme: dark;\r
}\r
\r
@media (forced-colors: active) {\r
  .cu-root {\r
    --cu-border: CanvasText;\r
    --cu-border-strong: CanvasText;\r
  }\r
}\r
`,ih=`/* ==========================================================================\r
   CA Unpacker — React primitives\r
   --------------------------------------------------------------------------\r
   Scoping contract: every selector in this file begins with \`.cu-root\`.\r
   (The token file may also open with \`.cu-root[data-cu-theme=...]\`, which is\r
   still a \`.cu-root\` compound.) That means this layer cannot match a single\r
   element outside a React screen, cannot be reordered into the legacy cascade,\r
   and cannot restyle the legacy pages it is mounted beside.\r
   ========================================================================== */\r
\r
.cu-root,\r
.cu-root *,\r
.cu-root *::before,\r
.cu-root *::after {\r
  box-sizing: border-box;\r
}\r
\r
.cu-root :focus-visible {\r
  outline: 2px solid var(--cu-focus);\r
  outline-offset: 1px;\r
  border-radius: var(--cu-radius-sm);\r
}\r
\r
.cu-root ::selection {\r
  background: var(--cu-accent-wash);\r
  color: var(--cu-ink);\r
}\r
\r
/* ---------- tone utilities ------------------------------------------------ */\r
\r
.cu-root .cu-tone-ok {\r
  color: var(--cu-ok);\r
}\r
.cu-root .cu-tone-warn {\r
  color: var(--cu-warn);\r
}\r
.cu-root .cu-tone-bad {\r
  color: var(--cu-bad);\r
}\r
.cu-root .cu-tone-mute {\r
  color: var(--cu-ink-2);\r
}\r
\r
/* ---------- screen scaffolding -------------------------------------------- */\r
\r
.cu-root .cu-screen {\r
  display: grid;\r
  gap: var(--cu-space-8);\r
  padding: var(--cu-space-8) var(--cu-space-10) var(--cu-space-11);\r
  background: var(--cu-ground);\r
  color: var(--cu-ink);\r
  min-width: 0;\r
}\r
\r
/* A grid item defaults to min-width:auto and therefore refuses to shrink below\r
   its content's min-content width. A table with a 1360px floor would then push\r
   the whole page sideways instead of scrolling inside its own box. */\r
.cu-root .cu-screen > * {\r
  min-width: 0;\r
}\r
\r
.cu-root .cu-screen__head {\r
  display: flex;\r
  align-items: flex-start;\r
  justify-content: space-between;\r
  gap: var(--cu-space-7);\r
  flex-wrap: wrap;\r
}\r
\r
.cu-root .cu-screen__titles {\r
  min-width: 0;\r
}\r
\r
.cu-root .cu-kicker {\r
  margin: 0 0 var(--cu-space-2);\r
  font-size: var(--cu-text-label);\r
  line-height: var(--cu-leading-label);\r
  letter-spacing: 0.12em;\r
  text-transform: uppercase;\r
  color: var(--cu-ink-3);\r
}\r
\r
.cu-root .cu-title {\r
  margin: 0;\r
  font-size: var(--cu-text-display);\r
  line-height: var(--cu-leading-display);\r
  letter-spacing: var(--cu-track-display);\r
  font-weight: 600;\r
  color: var(--cu-ink);\r
}\r
\r
.cu-root .cu-lede {\r
  margin: var(--cu-space-2) 0 0;\r
  max-width: 74ch;\r
  font-size: var(--cu-text-body);\r
  line-height: var(--cu-leading-body);\r
  color: var(--cu-ink-2);\r
}\r
\r
.cu-root .cu-section {\r
  display: grid;\r
  gap: var(--cu-space-3);\r
  min-width: 0;\r
}\r
\r
.cu-root .cu-section__head {\r
  display: flex;\r
  align-items: baseline;\r
  justify-content: space-between;\r
  gap: var(--cu-space-5);\r
  flex-wrap: wrap;\r
}\r
\r
.cu-root .cu-section__title {\r
  margin: 0;\r
  font-size: var(--cu-text-headline);\r
  line-height: var(--cu-leading-headline);\r
  font-weight: 600;\r
  letter-spacing: -0.01em;\r
  color: var(--cu-ink);\r
}\r
\r
.cu-root .cu-section__note {\r
  margin: 0;\r
  font-size: var(--cu-text-label);\r
  line-height: var(--cu-leading-label);\r
  color: var(--cu-ink-2);\r
}\r
\r
/* ---------- stat card ------------------------------------------------------ */\r
\r
.cu-root .cu-stats {\r
  display: grid;\r
  grid-template-columns: repeat(auto-fit, minmax(190px, 1fr));\r
  gap: var(--cu-space-5);\r
}\r
\r
.cu-root .cu-stat {\r
  display: grid;\r
  grid-template-rows: auto 1fr auto;\r
  gap: var(--cu-space-2);\r
  padding: var(--cu-space-5) var(--cu-space-6);\r
  background: var(--cu-surface);\r
  border: 1px solid var(--cu-border);\r
  border-radius: var(--cu-radius-lg);\r
  min-width: 0;\r
}\r
\r
.cu-root .cu-stat__label {\r
  display: flex;\r
  align-items: center;\r
  gap: var(--cu-space-2);\r
  margin: 0;\r
  font-size: var(--cu-text-label);\r
  line-height: var(--cu-leading-label);\r
  font-weight: 500;\r
  letter-spacing: 0.02em;\r
  color: var(--cu-ink-2);\r
}\r
\r
/* a 2px-radius square, the same state vocabulary as the client rail */\r
.cu-root .cu-stat__mark {\r
  width: 8px;\r
  height: 8px;\r
  flex: 0 0 8px;\r
  border-radius: var(--cu-radius-xs);\r
  background: var(--cu-ink-3);\r
}\r
\r
.cu-root .cu-stat__mark[data-tone="ok"] {\r
  background: var(--cu-ok);\r
}\r
.cu-root .cu-stat__mark[data-tone="warn"] {\r
  background: var(--cu-warn);\r
}\r
.cu-root .cu-stat__mark[data-tone="bad"] {\r
  background: var(--cu-bad);\r
}\r
.cu-root .cu-stat__mark[data-tone="accent"] {\r
  background: var(--cu-accent);\r
}\r
\r
.cu-root .cu-stat__figure {\r
  margin: 0;\r
  align-self: end;\r
  font-family: var(--cu-font-figure);\r
  font-size: var(--cu-text-display);\r
  font-weight: 500;\r
  line-height: 1.15;\r
  letter-spacing: -0.01em;\r
  font-variant-numeric: tabular-nums;\r
  font-feature-settings: "tnum" 1;\r
  color: var(--cu-ink);\r
  overflow-wrap: anywhere;\r
}\r
\r
.cu-root .cu-stat__figure[data-unit="currency"] {\r
  letter-spacing: 0;\r
}\r
\r
.cu-root .cu-stat__foot {\r
  display: flex;\r
  align-items: baseline;\r
  justify-content: space-between;\r
  gap: var(--cu-space-3);\r
  padding-top: var(--cu-space-2);\r
  border-top: 1px solid var(--cu-border);\r
  font-size: var(--cu-text-label);\r
  line-height: var(--cu-leading-label);\r
  color: var(--cu-ink-2);\r
}\r
\r
.cu-root .cu-stat__meta {\r
  min-width: 0;\r
  overflow: hidden;\r
  text-overflow: ellipsis;\r
  white-space: nowrap;\r
}\r
\r
.cu-root .cu-stat__delta {\r
  font-family: var(--cu-font-figure);\r
  font-variant-numeric: tabular-nums;\r
  white-space: nowrap;\r
  color: var(--cu-ink-2);\r
}\r
\r
.cu-root .cu-stat__delta[data-tone="ok"] {\r
  color: var(--cu-ok);\r
}\r
.cu-root .cu-stat__delta[data-tone="warn"] {\r
  color: var(--cu-warn);\r
}\r
.cu-root .cu-stat__delta[data-tone="bad"] {\r
  color: var(--cu-bad);\r
}\r
\r
/* ---------- data table ------------------------------------------------------ */\r
\r
.cu-root .cu-table {\r
  border: 1px solid var(--cu-border);\r
  border-radius: var(--cu-radius-lg);\r
  background: var(--cu-surface);\r
  overflow: hidden;\r
  min-width: 0;\r
}\r
\r
.cu-root .cu-table__scroll {\r
  /* The header sticks inside this box. The page itself never scrolls. */\r
  max-height: var(--cu-table-max-h, 320px);\r
  overflow: auto;\r
  overscroll-behavior: contain;\r
}\r
\r
.cu-root .cu-table__el {\r
  /* Fixed layout pins the columns; min-width is the floor below which the\r
     wrapper scrolls instead of squeezing a header into an ellipsis. */\r
  width: 100%;\r
  min-width: var(--cu-table-min-w, 860px);\r
  table-layout: fixed;\r
  /* separate is required: the collapsed border model drops position: sticky\r
     on <th> in Chromium. This is the defect the legacy table has. */\r
  border-collapse: separate;\r
  border-spacing: 0;\r
}\r
\r
.cu-root .cu-table__el th {\r
  position: sticky;\r
  top: 0;\r
  z-index: 1;\r
  /* opaque, or rows show through the header as they pass under it */\r
  background: var(--cu-surface-2);\r
  border-bottom: 1px solid var(--cu-border-strong);\r
  padding: var(--cu-space-3) var(--cu-space-4);\r
  text-align: left;\r
  vertical-align: bottom;\r
  font-size: var(--cu-text-label);\r
  font-weight: 500;\r
  line-height: 1.3;\r
  letter-spacing: 0.02em;\r
  color: var(--cu-ink-2);\r
  /* the header never truncates: it wraps to a second line instead */\r
  white-space: normal;\r
  overflow: visible;\r
  text-overflow: clip;\r
  word-break: normal;\r
  hyphens: none;\r
}\r
\r
.cu-root .cu-table__el th[data-align="right"],\r
.cu-root .cu-table__el td[data-align="right"] {\r
  text-align: right;\r
}\r
\r
.cu-root .cu-table__el td {\r
  height: var(--cu-row-h);\r
  padding: 0 var(--cu-space-4);\r
  border-bottom: 1px solid var(--cu-border);\r
  font-size: var(--cu-text-body);\r
  line-height: var(--cu-leading-body);\r
  color: var(--cu-ink);\r
  vertical-align: middle;\r
  overflow: hidden;\r
  text-overflow: ellipsis;\r
  white-space: nowrap;\r
}\r
\r
.cu-root .cu-table__el tbody tr:last-child td {\r
  border-bottom: 0;\r
}\r
\r
.cu-root .cu-table__el tbody tr:hover td {\r
  background: var(--cu-surface-3);\r
}\r
\r
.cu-root .cu-table__el tbody tr[data-selected="true"] td {\r
  background: var(--cu-accent-wash);\r
}\r
\r
.cu-root .cu-table__el .cu-num {\r
  font-family: var(--cu-font-figure);\r
  font-variant-numeric: tabular-nums;\r
  font-feature-settings: "tnum" 1;\r
  font-size: var(--cu-text-figure);\r
}\r
\r
.cu-root .cu-table__el .cu-id {\r
  font-family: var(--cu-font-figure);\r
  font-size: var(--cu-text-label);\r
  letter-spacing: 0.01em;\r
  color: var(--cu-ink-2);\r
}\r
\r
/* the one column that must never wrap or clip */\r
.cu-root .cu-table__el th[data-col="actions"],\r
.cu-root .cu-table__el td[data-col="actions"] {\r
  white-space: nowrap;\r
  text-align: right;\r
  overflow: visible;\r
  text-overflow: clip;\r
}\r
\r
.cu-root .cu-table__actions {\r
  display: flex;\r
  align-items: center;\r
  justify-content: flex-end;\r
  gap: var(--cu-space-2);\r
  flex-wrap: nowrap;\r
}\r
\r
.cu-root .cu-table__foot {\r
  display: flex;\r
  align-items: center;\r
  justify-content: space-between;\r
  gap: var(--cu-space-5);\r
  padding: var(--cu-space-3) var(--cu-space-4);\r
  border-top: 1px solid var(--cu-border);\r
  background: var(--cu-surface-2);\r
  font-size: var(--cu-text-label);\r
  line-height: var(--cu-leading-label);\r
  color: var(--cu-ink-2);\r
}\r
\r
.cu-root .cu-table__foot strong {\r
  font-family: var(--cu-font-figure);\r
  font-variant-numeric: tabular-nums;\r
  font-weight: 500;\r
  color: var(--cu-ink);\r
}\r
\r
/* ---------- buttons and pills ---------------------------------------------- */\r
\r
.cu-root .cu-btn {\r
  display: inline-flex;\r
  align-items: center;\r
  justify-content: center;\r
  gap: var(--cu-space-2);\r
  height: var(--cu-control-h-compact);\r
  padding: 0 var(--cu-space-4);\r
  border-radius: var(--cu-radius-lg);\r
  border: 1px solid var(--cu-border-strong);\r
  background: var(--cu-surface);\r
  color: var(--cu-ink);\r
  font-family: inherit;\r
  font-size: var(--cu-text-title);\r
  font-weight: 500;\r
  line-height: 1;\r
  white-space: nowrap;\r
  cursor: pointer;\r
}\r
\r
.cu-root .cu-btn:hover {\r
  background: var(--cu-surface-3);\r
}\r
\r
.cu-root .cu-btn--primary {\r
  background: var(--cu-accent);\r
  border-color: transparent;\r
  color: var(--cu-accent-ink);\r
}\r
\r
.cu-root .cu-btn--primary:hover {\r
  background: var(--cu-accent-hover);\r
}\r
\r
.cu-root .cu-btn--ghost {\r
  background: transparent;\r
  border-color: transparent;\r
  color: var(--cu-ink-2);\r
}\r
\r
.cu-root .cu-btn--ghost:hover {\r
  background: var(--cu-surface-3);\r
  color: var(--cu-ink);\r
}\r
\r
.cu-root .cu-btn[aria-pressed="true"] {\r
  background: var(--cu-accent-wash);\r
  color: var(--cu-accent);\r
  border-color: transparent;\r
}\r
\r
.cu-root .cu-btn--danger {\r
  border-color: var(--cu-border-strong);\r
  color: var(--cu-bad);\r
}\r
\r
.cu-root .cu-btn--danger:hover {\r
  background: var(--cu-bad-wash);\r
}\r
\r
.cu-root .cu-pill {\r
  display: inline-flex;\r
  align-items: center;\r
  gap: var(--cu-space-2);\r
  height: 22px;\r
  padding: 0 var(--cu-space-3);\r
  border-radius: var(--cu-radius-md);\r
  border: 1px solid var(--cu-border-strong);\r
  background: transparent;\r
  font-size: var(--cu-text-label);\r
  line-height: 1;\r
  font-weight: 500;\r
  white-space: nowrap;\r
  color: var(--cu-ink-2);\r
}\r
\r
.cu-root .cu-pill[data-tone="ok"] {\r
  border-color: transparent;\r
  background: var(--cu-ok-wash);\r
  color: var(--cu-ok);\r
}\r
.cu-root .cu-pill[data-tone="warn"] {\r
  border-color: transparent;\r
  background: var(--cu-warn-wash);\r
  color: var(--cu-warn);\r
}\r
.cu-root .cu-pill[data-tone="bad"] {\r
  border-color: transparent;\r
  background: var(--cu-bad-wash);\r
  color: var(--cu-bad);\r
}\r
.cu-root .cu-pill[data-tone="accent"] {\r
  border-color: transparent;\r
  background: var(--cu-accent-wash);\r
  color: var(--cu-accent);\r
}\r
\r
.cu-root .cu-dot {\r
  width: 6px;\r
  height: 6px;\r
  flex: 0 0 6px;\r
  border-radius: 50%;\r
  background: currentColor;\r
}\r
\r
.cu-root .cu-dot[data-live="true"] {\r
  animation: cu-pulse 1.6s ease-in-out infinite;\r
}\r
\r
/* ---------- empty / loading / error state ----------------------------------- */\r
\r
.cu-root .cu-state {\r
  display: grid;\r
  justify-items: center;\r
  align-content: center;\r
  gap: var(--cu-space-3);\r
  padding: var(--cu-space-11) var(--cu-space-7);\r
  min-height: 168px;\r
  text-align: center;\r
  background: var(--cu-surface);\r
  border: 1px solid var(--cu-border);\r
  border-radius: var(--cu-radius-lg);\r
  color: var(--cu-ink);\r
}\r
\r
.cu-root .cu-state__icon {\r
  display: grid;\r
  place-items: center;\r
  width: 32px;\r
  height: 32px;\r
  border: 1px solid var(--cu-border-strong);\r
  border-radius: var(--cu-radius-md);\r
  color: var(--cu-ink-2);\r
}\r
\r
.cu-root .cu-state[data-variant="error"] .cu-state__icon,\r
.cu-root .cu-state[data-variant="unavailable"] .cu-state__icon {\r
  color: var(--cu-warn);\r
  border-color: var(--cu-warn);\r
}\r
\r
.cu-root .cu-state__title {\r
  margin: 0;\r
  font-size: var(--cu-text-headline);\r
  line-height: var(--cu-leading-headline);\r
  font-weight: 600;\r
}\r
\r
.cu-root .cu-state__body {\r
  margin: 0;\r
  max-width: 48ch;\r
  font-size: var(--cu-text-body);\r
  line-height: var(--cu-leading-body);\r
  color: var(--cu-ink-2);\r
}\r
\r
.cu-root .cu-state__actions {\r
  display: flex;\r
  gap: var(--cu-space-3);\r
  margin-top: var(--cu-space-2);\r
  flex-wrap: wrap;\r
  justify-content: center;\r
}\r
\r
/* loading skeleton: opacity only, and it stops under reduced motion */\r
.cu-root .cu-skeleton {\r
  display: grid;\r
  gap: var(--cu-space-3);\r
  width: 100%;\r
  max-width: 520px;\r
  margin-top: var(--cu-space-2);\r
}\r
\r
.cu-root .cu-skeleton__bar {\r
  height: 10px;\r
  border-radius: var(--cu-radius-xs);\r
  background: var(--cu-border-strong);\r
  animation: cu-skeleton 1.4s ease-in-out infinite;\r
}\r
\r
.cu-root .cu-skeleton__bar:nth-child(2) {\r
  width: 82%;\r
}\r
\r
.cu-root .cu-skeleton__bar:nth-child(3) {\r
  width: 64%;\r
}\r
\r
/* a skeleton bar inside a table cell */\r
.cu-root .cu-skeleton__bar--row {\r
  display: block;\r
  height: 8px;\r
  max-width: 100%;\r
  margin: 0;\r
}\r
\r
.cu-root .cu-table .cu-state {\r
  border: 0;\r
  border-radius: 0;\r
}\r
\r
.cu-root .cu-visually-hidden {\r
  position: absolute;\r
  width: 1px;\r
  height: 1px;\r
  margin: -1px;\r
  padding: 0;\r
  border: 0;\r
  overflow: hidden;\r
  clip: rect(0 0 0 0);\r
  white-space: nowrap;\r
}\r
\r
@keyframes cu-pulse {\r
  0%,\r
  100% {\r
    opacity: 1;\r
  }\r
  50% {\r
    opacity: 0.35;\r
  }\r
}\r
\r
@keyframes cu-skeleton {\r
  0%,\r
  100% {\r
    opacity: 0.55;\r
  }\r
  50% {\r
    opacity: 1;\r
  }\r
}\r
\r
@media (prefers-reduced-motion: reduce) {\r
  .cu-root *,\r
  .cu-root *::before,\r
  .cu-root *::after {\r
    animation-duration: 0.001ms !important;\r
    animation-iteration-count: 1 !important;\r
    transition-duration: 0.001ms !important;\r
  }\r
}\r
\r
/* ---------- demo-only chrome -----------------------------------------------\r
   Used by the demo page, never by a screen. Still \`.cu-root\`-scoped, so the\r
   demo can be mounted beside the legacy app without touching it.\r
   -------------------------------------------------------------------------- */\r
\r
.cu-root .cu-demo__bar {\r
  display: flex;\r
  align-items: center;\r
  gap: var(--cu-space-3);\r
  flex-wrap: wrap;\r
  padding: var(--cu-space-3) var(--cu-space-4);\r
  border: 1px solid var(--cu-border);\r
  border-radius: var(--cu-radius-lg);\r
  background: var(--cu-surface);\r
}\r
\r
.cu-root .cu-demo__bar-sep {\r
  width: 1px;\r
  height: 20px;\r
  background: var(--cu-border);\r
}\r
\r
.cu-root .cu-demo__grid2 {\r
  display: grid;\r
  grid-template-columns: repeat(auto-fit, minmax(320px, 1fr));\r
  gap: var(--cu-space-5);\r
}\r
\r
.cu-root .cu-demo__log {\r
  margin: 0;\r
  padding: var(--cu-space-4);\r
  max-height: 200px;\r
  overflow: auto;\r
  background: var(--cu-paper);\r
  color: var(--cu-paper-ink);\r
  border-radius: var(--cu-radius-md);\r
  font-family: var(--cu-font-figure);\r
  font-size: var(--cu-text-label);\r
  line-height: 1.55;\r
  white-space: pre-wrap;\r
}\r
\r
.cu-root .cu-demo__log-line[data-tone="warn"] {\r
  color: #8a5a12;\r
}\r
`,rh=`/* ==========================================================================
   Screen styles: Reconciliation Control Centre
   --------------------------------------------------------------------------
   Same scoping contract as the primitives: every selector starts with
   \`.cu-root\`, so nothing here can reach the legacy pages this screen is
   mounted beside. Only layout and the few structures the primitives do not
   own (scope strip, filter bar, chips) live here; colour, type and spacing
   come from the tokens.
   ========================================================================== */

.cu-root.cu-recon {
  min-width: 0;
}

.cu-root .cu-recon__head-actions {
  display: flex;
  align-items: center;
  gap: var(--cu-space-3);
  flex-wrap: wrap;
  justify-content: flex-end;
}

/* ---------- mock-data banner ---------------------------------------------- */

.cu-root .cu-recon__mock {
  display: flex;
  align-items: center;
  gap: var(--cu-space-4);
  padding: var(--cu-space-3) var(--cu-space-5);
  border: 1px solid var(--cu-warn);
  border-left-width: 3px;
  border-radius: var(--cu-radius-md);
  background: var(--cu-warn-wash);
  color: var(--cu-ink);
}

.cu-root .cu-recon__mock p {
  margin: 0;
  font-size: var(--cu-text-title);
  line-height: var(--cu-leading-title);
}

.cu-root .cu-recon__mock .cu-pill {
  flex: 0 0 auto;
}

/* ---------- scope strip ---------------------------------------------------- */

.cu-root .cu-scope {
  display: grid;
  gap: var(--cu-space-3);
  padding: var(--cu-space-4) var(--cu-space-6);
  background: var(--cu-surface);
  border: 1px solid var(--cu-border-strong);
  border-radius: var(--cu-radius-lg);
  min-width: 0;
}

.cu-root .cu-scope__head {
  display: flex;
  align-items: center;
  gap: var(--cu-space-3);
  flex-wrap: wrap;
}

.cu-root .cu-scope__title {
  margin: 0;
  font-size: var(--cu-text-label);
  line-height: var(--cu-leading-label);
  font-weight: 600;
  letter-spacing: 0.12em;
  text-transform: uppercase;
  color: var(--cu-ink-2);
}

.cu-root .cu-scope__busy {
  font-size: var(--cu-text-label);
  color: var(--cu-ink-2);
}

.cu-root .cu-scope__grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
  gap: var(--cu-space-3) var(--cu-space-7);
  margin: 0;
  min-width: 0;
}

.cu-root .cu-scope__item {
  display: grid;
  gap: 2px;
  min-width: 0;
  padding-left: var(--cu-space-3);
  border-left: 2px solid var(--cu-border);
}

.cu-root .cu-scope__item[data-emphasis] {
  border-left-color: var(--cu-warn);
}

.cu-root .cu-scope__item dt {
  font-size: var(--cu-text-label);
  line-height: var(--cu-leading-label);
  font-weight: 500;
  letter-spacing: 0.02em;
  color: var(--cu-ink-2);
}

.cu-root .cu-scope__item dd {
  margin: 0;
  font-size: var(--cu-text-body);
  line-height: var(--cu-leading-body);
  font-weight: 600;
  color: var(--cu-ink);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.cu-root .cu-scope__item[data-emphasis] dd {
  color: var(--cu-warn);
}

.cu-root .cu-scope__warn {
  display: flex;
  align-items: center;
  gap: var(--cu-space-2);
  margin: 0;
  padding-top: var(--cu-space-2);
  border-top: 1px solid var(--cu-border);
  font-size: var(--cu-text-label);
  line-height: var(--cu-leading-label);
  color: var(--cu-warn);
}

/* ---------- filter bar ----------------------------------------------------- */

.cu-root .cu-filterbar {
  display: grid;
  gap: var(--cu-space-4);
  padding: var(--cu-space-4) var(--cu-space-6);
  background: var(--cu-surface);
  border: 1px solid var(--cu-border);
  border-radius: var(--cu-radius-lg);
  min-width: 0;
}

.cu-root .cu-filterbar__head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: var(--cu-space-5);
  flex-wrap: wrap;
}

.cu-root .cu-filterbar__title {
  min-width: 0;
}

.cu-root .cu-filterbar__title h2 {
  margin: 0;
  font-size: var(--cu-text-title);
  line-height: var(--cu-leading-title);
  font-weight: 600;
  letter-spacing: 0.02em;
  color: var(--cu-ink);
}

.cu-root .cu-filterbar__state {
  margin: 2px 0 0;
  font-size: var(--cu-text-label);
  line-height: var(--cu-leading-label);
  color: var(--cu-ink-2);
}

.cu-root .cu-filterbar__grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(168px, 1fr));
  gap: var(--cu-space-3) var(--cu-space-5);
  min-width: 0;
}

.cu-root .cu-filterbar__applied {
  display: flex;
  align-items: center;
  gap: var(--cu-space-3);
  flex-wrap: wrap;
  padding-top: var(--cu-space-3);
  border-top: 1px solid var(--cu-border);
}

.cu-root .cu-filterbar__applied-label {
  font-size: var(--cu-text-label);
  font-weight: 600;
  letter-spacing: 0.08em;
  text-transform: uppercase;
  color: var(--cu-accent);
}

.cu-root .cu-chips {
  display: flex;
  align-items: center;
  gap: var(--cu-space-2);
  flex-wrap: wrap;
  margin: 0;
  padding: 0;
  list-style: none;
  min-width: 0;
}

/* ---------- one filter field (the native-select adapter) -------------------- */

.cu-root .cu-field {
  display: grid;
  gap: 3px;
  min-width: 0;
}

.cu-root .cu-field__label {
  display: flex;
  align-items: center;
  gap: var(--cu-space-2);
  font-size: var(--cu-text-label);
  line-height: var(--cu-leading-label);
  font-weight: 500;
  color: var(--cu-ink-2);
}

.cu-root .cu-field__mark {
  width: 5px;
  height: 5px;
  flex: 0 0 5px;
  border-radius: 1px;
  background: var(--cu-border-strong);
}

.cu-root .cu-field[data-applied] .cu-field__label {
  color: var(--cu-accent);
}

.cu-root .cu-field[data-applied] .cu-field__mark {
  background: var(--cu-accent);
}

.cu-root .cu-field__note {
  margin: 0;
  font-size: var(--cu-text-label);
  color: var(--cu-ink-2);
}

.cu-root .cu-select {
  width: 100%;
  height: var(--cu-control-h-compact);
  padding: 0 var(--cu-space-2);
  border: 1px solid var(--cu-border-strong);
  border-radius: var(--cu-radius-md);
  background: var(--cu-surface);
  color: var(--cu-ink);
  font-family: var(--cu-font-ui);
  font-size: var(--cu-text-title);
  line-height: 1;
}

.cu-root .cu-select:hover {
  border-color: var(--cu-ink-3);
}

.cu-root .cu-field[data-applied] .cu-select {
  border-color: var(--cu-accent);
  background: var(--cu-accent-wash);
  font-weight: 600;
}

.cu-root .cu-select:disabled {
  color: var(--cu-ink-2);
  background: var(--cu-surface-2);
}

/* ---------- applied-filter chips ------------------------------------------ */

.cu-root .cu-chip {
  display: inline-flex;
  align-items: center;
  gap: var(--cu-space-2);
  height: 24px;
  padding: 0 var(--cu-space-2) 0 var(--cu-space-3);
  border: 1px solid var(--cu-accent);
  border-radius: var(--cu-radius-md);
  background: var(--cu-accent-wash);
  color: var(--cu-accent);
  font-family: inherit;
  font-size: var(--cu-text-label);
  line-height: 1;
  cursor: pointer;
  max-width: 320px;
  min-width: 0;
}

.cu-root .cu-chip:hover {
  background: var(--cu-surface-3);
}

.cu-root .cu-chip__key {
  font-weight: 600;
  letter-spacing: 0.02em;
  white-space: nowrap;
}

.cu-root .cu-chip__value {
  color: var(--cu-ink);
  font-weight: 500;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.cu-root .cu-chip__x {
  display: grid;
  place-items: center;
  width: 16px;
  height: 16px;
  flex: 0 0 16px;
  border-radius: var(--cu-radius-xs);
  background: var(--cu-surface);
  color: var(--cu-accent);
  font-size: 13px;
  line-height: 1;
}

/* ---------- KPI row -------------------------------------------------------- */

.cu-root .cu-recon__kpis {
  min-width: 0;
}

/* Four fixed columns, so a card always sits directly under the card it is
   compared with: matched above unmatched, records above duplicates. Auto-fit
   would reflow the row and break that pairing. */
.cu-root .cu-recon__kpis .cu-stats {
  grid-template-columns: repeat(4, minmax(0, 1fr));
}

@media (max-width: 1000px) {
  .cu-root .cu-recon__kpis .cu-stats {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}

@media (max-width: 640px) {
  .cu-root .cu-recon__kpis .cu-stats {
    grid-template-columns: minmax(0, 1fr);
  }
}

.cu-root .cu-recon__stat-skeleton .cu-skeleton__bar--figure {
  display: block;
  height: 20px;
  width: 62%;
  margin: 2px 0;
}

/* ---------- table cells --------------------------------------------------- */

.cu-root .cu-recon__cell {
  display: block;
  min-width: 0;
}

.cu-root .cu-recon__stack {
  display: grid;
  gap: 0;
  min-width: 0;
}

.cu-root .cu-recon__run {
  display: grid;
  gap: 0;
}

.cu-root .cu-recon__strong {
  display: block;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-weight: 500;
}

.cu-root .cu-recon__sub {
  display: block;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: var(--cu-text-label);
  line-height: 1.35;
  color: var(--cu-ink-2);
}

/* The type label is the one cell allowed to wrap: it is the longest string in
   the table and an ellipsis there hides which sources a run compared. */
.cu-root .cu-recon__cell.cu-recon__type {
  white-space: normal;
  line-height: 1.3;
}

.cu-root .cu-recon__when {
  display: block;
  font-size: var(--cu-text-title);
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
}

/* compact row actions: still a 24px target, never wrapped by the cell */
.cu-root .cu-recon__act {
  height: 24px;
  padding: 0 var(--cu-space-2);
  font-size: var(--cu-text-label);
  font-weight: 600;
  color: var(--cu-accent);
}

.cu-root .cu-recon__act:hover {
  color: var(--cu-accent-hover);
}

.cu-root .cu-recon__act:disabled {
  color: var(--cu-ink-2);
  background: transparent;
}

.cu-root .cu-recon__pager {
  display: flex;
  align-items: center;
  gap: var(--cu-space-2);
  white-space: nowrap;
}

.cu-root .cu-recon__page {
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
}

/* ---------- notice and footer --------------------------------------------- */

.cu-root .cu-recon__notice {
  margin: var(--cu-space-3) 0 0;
  padding: var(--cu-space-2) var(--cu-space-4);
  border-left: 3px solid var(--cu-border-strong);
  background: var(--cu-surface-2);
  font-size: var(--cu-text-title);
  line-height: var(--cu-leading-title);
  color: var(--cu-ink);
}

.cu-root .cu-recon__notice[data-tone="ok"] {
  border-left-color: var(--cu-ok);
  background: var(--cu-ok-wash);
}

.cu-root .cu-recon__notice[data-tone="bad"] {
  border-left-color: var(--cu-bad);
  background: var(--cu-bad-wash);
}

.cu-root .cu-recon__foot {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: var(--cu-space-5);
  flex-wrap: wrap;
  padding-top: var(--cu-space-3);
  border-top: 1px solid var(--cu-border);
  font-size: var(--cu-text-label);
  line-height: var(--cu-leading-label);
  color: var(--cu-ink-2);
}
`;var Y=oc();class un extends Error{code="bridge-unavailable";constructor(v="The desktop service is not connected."){super(v),this.name="BridgeUnavailableError"}}class sa extends Error{code;method;pythonName;constructor(v,b,f,z,X){super(b),this.name="BridgeCallError",this.method=v,this.code=f,z!==void 0&&(this.pythonName=z),X!==void 0&&(this.cause=X)}}const sh=1e4,oh=60;function Vn(){const v=(typeof window>"u"?void 0:window.pywebview)?.api;return v&&typeof v=="object"?v:null}function Hr(){return Vn()!==null}async function Br(i={}){const v=i.timeoutMs??sh,b=i.pollMs??oh,f=i.signal,z=Vn();if(z)return z;const X=Date.now()+v;return new Promise((M,K)=>{let R=!1,y;const Z=he=>{R||(R=!0,y!==void 0&&clearTimeout(y),window.removeEventListener("pywebviewready",J),f?.removeEventListener("abort",ae),M(he))},J=()=>{const he=Vn();he&&Z(he)},ae=()=>{R||(R=!0,y!==void 0&&clearTimeout(y),window.removeEventListener("pywebviewready",J),K(f?.reason??new Error("aborted")))},ue=()=>{if(R)return;const he=Vn();if(he){Z(he);return}if(Date.now()>=X){Z(null);return}y=setTimeout(ue,b)};window.addEventListener("pywebviewready",J),f?.addEventListener("abort",ae,{once:!0}),ue()})}function qr(i){let v=!1,b=null;const f=()=>{const z=Vn();!z||v||(v=!0,b?.(),i(z))};return Hr()?(f(),()=>{v=!0}):(window.addEventListener("pywebviewready",f),b=()=>window.removeEventListener("pywebviewready",f),()=>{v=!0,b?.()})}function Yr(i){return!i||typeof i!="object"?!1:i.ok===!1}function dc(i){if(typeof i=="string"&&i.trim())return i;if(i instanceof Error)return i.message;if(i&&typeof i=="object")try{return JSON.stringify(i)}catch{return String(i)}return String(i??"unknown error")}function Gr(i,v){const b=v instanceof Error?v:void 0,f=b&&b.name&&b.name!=="Error"&&b.name!=="BridgeCallError"?b.name:void 0,z=b?b.message:dc(v);return new sa(i,f?`${f}: ${z}`:z||`${i} failed`,"python-error",f,v)}function fh(i){const v=async(b,f,z)=>{const X=i[b];if(typeof X!="function")throw new un(`This desktop build does not expose \`${b}\` yet.`);let M;try{M=await X.apply(i,f)}catch(K){throw Gr(b,K)}if(!z&&Yr(M))throw new sa(b,dc(M.error)||`${b} reported a failure.`,"service-error");return M};return{mode:"ready",available:()=>!0,methods:()=>Object.keys(i).filter(b=>typeof i[b]=="function"),call:(b,...f)=>v(b,f,!1),raw:(b,...f)=>v(b,f,!0)}}function Lr(i){const v=async(b,f,z)=>{const X=i[b];if(typeof X!="function")throw new un(`The mock bridge has no handler for \`${b}\`.`);let M;try{M=await X(...f)}catch(K){if(K instanceof sa)throw K;const R=Gr(b,K);throw new sa(b,R.message,"mock-error",R.pythonName,K)}if(!z&&Yr(M))throw new sa(b,dc(M.error)||`${b} reported a failure.`,"service-error");return M};return{mode:"mock",available:()=>!0,methods:()=>Object.keys(i),call:(b,...f)=>v(b,f,!1),raw:(b,...f)=>v(b,f,!0)}}async function Vl(i={}){const v=await Br(i);return v?fh(v):i.mock?Lr(i.mock):dh()}function dh(){const i=async v=>{throw new un(`\`${v}\` needs the desktop app. This page is running without it.`)};return{mode:"absent",available:()=>!1,methods:()=>[],call:v=>i(v),raw:v=>i(v)}}function hh({columns:i}){return s.jsx("tr",{"aria-hidden":"true",children:Array.from({length:i},(v,b)=>s.jsx("td",{children:s.jsx("span",{className:"cu-skeleton__bar cu-skeleton__bar--row",style:{width:b===0?"72%":b===1?"46%":"58%"}})},b))})}function hc({columns:i,rows:v,rowKey:b,caption:f,actions:z,actionsHeader:X="Actions",actionsWidth:M="136px",minWidth:K=860,maxHeight:R=320,loading:y=!1,loadingRows:Z=6,empty:J,footer:ae,selectedKey:ue=null}){if(!y&&v.length===0&&J)return s.jsx("div",{className:"cu-table",children:J});const he=i.length+(z?1:0);return s.jsxs("div",{className:"cu-table",children:[s.jsx("div",{className:"cu-table__scroll",style:{maxHeight:R},tabIndex:0,role:"region","aria-label":f,children:s.jsxs("table",{className:"cu-table__el",style:{minWidth:K},children:[s.jsx("caption",{className:"cu-visually-hidden",children:f}),s.jsxs("colgroup",{children:[i.map(ce=>s.jsx("col",{style:ce.width?{width:ce.width}:void 0},ce.key)),z&&s.jsx("col",{style:{width:M}})]}),s.jsx("thead",{children:s.jsxs("tr",{children:[i.map(ce=>s.jsx("th",{scope:"col","data-align":ce.align??"left",title:ce.hint,children:ce.header},ce.key)),z&&s.jsx("th",{scope:"col","data-col":"actions",children:X})]})}),s.jsx("tbody",{children:y?Array.from({length:Z},(ce,me)=>s.jsx(hh,{columns:he},`skeleton-${me}`)):v.map((ce,me)=>{const Te=b(ce,me);return s.jsxs("tr",{"data-selected":ue!==null&&ue===Te,"aria-current":ue!==null&&ue===Te?!0:void 0,children:[i.map(fe=>s.jsx("td",{"data-align":fe.align??"left",className:fe.fig?"cu-num":fe.id?"cu-id":void 0,children:fe.cell(ce)},fe.key)),z&&s.jsx("td",{"data-col":"actions",children:s.jsx("div",{className:"cu-table__actions",children:z(ce)})})]},Te)})})]})}),ae&&s.jsx("div",{className:"cu-table__foot",children:ae})]})}function mc({label:i,value:v,meta:b,delta:f,tone:z="neutral",unit:X="count",title:M,footer:K}){return s.jsxs("article",{className:"cu-stat","data-tone":z,children:[s.jsxs("p",{className:"cu-stat__label",children:[s.jsx("span",{className:"cu-stat__mark","data-tone":z,"aria-hidden":"true"}),i]}),s.jsx("p",{className:"cu-stat__figure","data-unit":X,title:M??v,children:v}),(b||f||K)&&s.jsxs("div",{className:"cu-stat__foot",children:[s.jsx("span",{className:"cu-stat__meta",title:b,children:b}),f&&s.jsx("span",{className:"cu-stat__delta","data-tone":z,children:f}),K]})]})}function vc({children:i,label:v}){return s.jsx("div",{className:"cu-stats",role:"group","aria-label":v,children:i})}function Kl({size:i=16,...v}){return{width:i,height:i,viewBox:"0 0 24 24",fill:"none",stroke:"currentColor",strokeWidth:1.5,strokeLinecap:"round",strokeLinejoin:"round","aria-hidden":!0,focusable:!1,...v}}function mh(i){return s.jsx("svg",{...Kl(i),children:s.jsx("path",{d:"M3 7.5A1.5 1.5 0 0 1 4.5 6h4l2 2.5h7A1.5 1.5 0 0 1 19 10v7a1.5 1.5 0 0 1-1.5 1.5h-13A1.5 1.5 0 0 1 3 17z"})})}function Xr(i){return s.jsxs("svg",{...Kl(i),children:[s.jsx("path",{d:"M12 4.5 21 19.5H3z"}),s.jsx("path",{d:"M12 10v4"}),s.jsx("path",{d:"M12 16.75v.01"})]})}function vh(i){return s.jsxs("svg",{...Kl(i),children:[s.jsx("rect",{x:"3.5",y:"5",width:"17",height:"14",rx:"1.5"}),s.jsx("path",{d:"M3.5 10h17M9.5 10v9M15 10v9"})]})}function ph(i){return s.jsxs("svg",{...Kl(i),children:[s.jsx("path",{d:"M9 4v5M15 4v5"}),s.jsx("path",{d:"M6.5 9h11v2.5a5.5 5.5 0 0 1-11 0z"}),s.jsx("path",{d:"M12 17v3"})]})}const gh={empty:{title:"Nothing here yet",body:"Once this screen has data, the rows appear here.",icon:s.jsx(mh,{})},loading:{title:"Loading",body:"Reading the latest run from this PC.",icon:s.jsx(vh,{})},error:{title:"Could not load this section",body:"The desktop service returned an error. Nothing was changed.",icon:s.jsx(Xr,{})},unavailable:{title:"Desktop service not connected",body:"This page is running in a browser, so the local service is not attached. Open the desktop app to read real figures.",icon:s.jsx(ph,{})}};function oa({variant:i="empty",title:v,body:b,icon:f,actions:z,busyLabel:X}){const M=gh[i],K=v??M.title,R=b??M.body,y=i==="loading";return s.jsxs("div",{className:"cu-state","data-variant":i,role:y?"status":void 0,"aria-busy":y||void 0,"aria-live":y?"polite":void 0,children:[y?s.jsx("span",{className:"cu-visually-hidden",children:X??K}):s.jsx("span",{className:"cu-state__icon","aria-hidden":"true",children:f??M.icon}),s.jsx("p",{className:"cu-state__title",children:K}),s.jsx("p",{className:"cu-state__body",children:R}),y&&s.jsxs("div",{className:"cu-skeleton","aria-hidden":"true",children:[s.jsx("span",{className:"cu-skeleton__bar"}),s.jsx("span",{className:"cu-skeleton__bar"}),s.jsx("span",{className:"cu-skeleton__bar"})]}),z&&s.jsx("div",{className:"cu-state__actions",children:z})]})}const _h=new Intl.NumberFormat("en-IN",{style:"currency",currency:"INR",minimumFractionDigits:2,maximumFractionDigits:2}),Qr=new Intl.NumberFormat("en-IN");function Zr(i){return i==null||!Number.isFinite(i)?"—":_h.format(i)}function xe(i){return i==null||!Number.isFinite(i)?"—":Qr.format(i)}function bh(i){return i==null||!Number.isFinite(i)?"—":i===0?"0.00":(i>0?"+":"−")+Qr.format(Math.abs(i))}function Vr(i,v=1){return i==null||!Number.isFinite(i)?"—":`${i.toFixed(v)}%`}function yh(i){if(!i)return"—";const v=new Date(i);return Number.isNaN(v.getTime())?"—":new Intl.DateTimeFormat("en-IN",{hour:"2-digit",minute:"2-digit",hour12:!1}).format(v)}function Kr(i){if(!i)return"—";const v=new Date(i);if(Number.isNaN(v.getTime()))return"—";const b=new Intl.DateTimeFormat("en-IN",{day:"2-digit",month:"short",year:"numeric"}).format(v),f=new Intl.DateTimeFormat("en-IN",{hour:"2-digit",minute:"2-digit",hour12:!1}).format(v);return`${b}, ${f}`}function Sh(i){if(!i)return"—";const v=new Date(i);return Number.isNaN(v.getTime())?"—":new Intl.DateTimeFormat("en-IN",{day:"2-digit",month:"short",year:"numeric"}).format(v)}const Jl=[{id:"r-1041",supplier:"Ganesh Packaging",invoice:"GP/26-27/0412",gstin:"29AABCG1234K1Z5",period:"Aug 2026",value2b:148250,books:148250,status:"matched"},{id:"r-1042",supplier:"Sunrise Chemicals",invoice:"SC-88420",gstin:"29AACCS7788M1Z2",period:"Aug 2026",value2b:92140.5,books:91240.5,status:"variance"},{id:"r-1043",supplier:"Kaveri Logistics",invoice:"KL/2026/1188",gstin:"29AAFCK4411P1ZQ",period:"Aug 2026",value2b:0,books:68400,status:"missing"},{id:"r-1044",supplier:"Nandi Steel Traders",invoice:"NST-77341",gstin:"29AADCN9922R1ZV",period:"Aug 2026",value2b:314900,books:314900,status:"matched"},{id:"r-1045",supplier:"Priya Print Works",invoice:"PPW/26/0091",gstin:"29AAECP3311L1Z8",period:"Aug 2026",value2b:47200,books:0,status:"missing"},{id:"r-1046",supplier:"Deccan Tooling Co",invoice:"DTC-2026-0457",gstin:"36AABCD5566N1ZK",period:"Aug 2026",value2b:221750,books:219150,status:"variance"},{id:"r-1047",supplier:"Anand Electricals",invoice:"AE/118/26",gstin:"29AAGCA2211H1ZP",period:"Aug 2026",value2b:38610,books:38610,status:"matched"},{id:"r-1048",supplier:"Mysore Paper Mills",invoice:"MPM-AC-6621",gstin:"29AABCM1100J1ZR",period:"Aug 2026",value2b:158400,books:158400,status:"held"},{id:"r-1049",supplier:"Trident Fabricators",invoice:"TF/26-27/221",gstin:"29AAHCT8899Q1ZM",period:"Aug 2026",value2b:76150,books:71400,status:"variance"},{id:"r-1050",supplier:"Sahyadri Hardware",invoice:"SH-33012",gstin:"29AAJCS4433T1ZY",period:"Aug 2026",value2b:0,books:24500,status:"missing"},{id:"r-1051",supplier:"Vikas Freight Services",invoice:"VFS/26/0845",gstin:"29AAKCV6677B1ZF",period:"Aug 2026",value2b:42900,books:42900,status:"matched"},{id:"r-1052",supplier:"Lalbagh Agro Supplies",invoice:"LAS-0092",gstin:"29AALCL9988G1Z9",period:"Aug 2026",value2b:18730,books:18730,status:"held"}],xh=[{label:"Matched lines",value:"6,918",meta:"of 7,412 GSTR-2B rows",delta:"93.3%",tone:"ok",unit:"count"},{label:"Open exceptions",value:"37",meta:"5 held for a human",delta:"+12",tone:"warn",unit:"count"},{label:"ITC at risk",value:"₹2,84,190.00",meta:"tax on unmatched invoices",delta:"2.4%",tone:"bad",unit:"currency"},{label:"Books vs 2B",value:"₹1,47,22,850.00",meta:"difference on 457 rows",delta:"−₹18,240.00",tone:"neutral",unit:"currency"}],Th={get_state:()=>({ok:!0,clients:3,periods:12}),get_recon_exceptions:i=>({ok:!0,rows:Jl,total:Jl.length,filters:i??{}})};function Eh(i,v){const b=new Error(v);return b.name=i,b}function Ah(i){return{get_state:async()=>({ok:!0,clients:3,periods:12}),get_recon_exceptions:i==="python-error"?async()=>{throw Eh("ValueError","Purchase register has no GSTIN column for Aug 2026; 3 supplier rows could not be tied out.")}:async()=>({ok:!0,rows:Jl,total:Jl.length}),list_recon_runs:i==="envelope-error"?async()=>({ok:!1,error:"Could not load reconciliation runs."}):async()=>({ok:!0,runs:[]})}}const wh={matched:"Matched",variance:"Variance",missing:"Not in 2B",held:"Held"},Nh={matched:"ok",variance:"warn",missing:"bad",held:"warn"};function zh(){const i=new URLSearchParams(window.location.search).get("theme");return i==="light"||i==="dark"?i:"auto"}function Jr(i){return i instanceof sa?i.code==="service-error"?`The desktop service reported a failure. ${i.message}`:i.message:i instanceof un||i instanceof Error?i.message:String(i)}const Rh="12%";function Oh(){return new Date().toTimeString().slice(0,8)}function Mh(){const i=performance.getEntriesByType("resource");return{protocol:window.location.protocol,moduleScripts:Array.from(document.querySelectorAll("script")).filter(v=>v.type==="module").length,globalApi:typeof window.CAUiReact,resources:i.length,remoteResources:i.filter(v=>/^https?:/i.test(v.name)).length}}function jh({onThemeChange:i}){const[v,b]=Y.useState(zh),[f,z]=Y.useState("loading"),[X,M]=Y.useState([]),[K,R]=Y.useState(null),[y,Z]=Y.useState(null),[J,ae]=Y.useState("absent"),[ue,he]=Y.useState([]),[ce,me]=Y.useState(!1),[Te,fe]=Y.useState(null),Me=Y.useRef(null),Ge=Y.useRef(null),q=Y.useCallback(A=>{he(G=>[...G.slice(-60),`${Oh()}  ${A}`])},[]),Ne=Y.useCallback(async A=>{z("loading"),Z(null);try{const G=await A.call("get_recon_exceptions",{status:"open"}),d=Array.isArray(G.rows)?G.rows:[];M(d),z("ready"),q(`get_recon_exceptions -> ok, ${d.length} rows`)}catch(G){const d=Jr(G);M([]),Z({title:"Could not load exceptions",body:d}),z("error"),q(`get_recon_exceptions -> rejected: ${d}`)}},[q]),Le=Y.useCallback(async A=>{z("loading"),q(`${A}: waiting for window.pywebview.api (700ms cap)`);const G=await Vl({timeoutMs:700,mock:Th});Me.current=G,ae(G.mode),q(`bridge: mode=${G.mode}`+(G.mode==="ready"?`, methods=${G.methods().length}`:"")),await Ne(G)},[q,Ne]);Y.useEffect(()=>{Le("mount");const A=setTimeout(()=>fe(Mh()),250);return()=>{clearTimeout(A),Ge.current&&clearTimeout(Ge.current)}},[Le]);const it=A=>{window.pywebview={api:Ah(A)},me(!0),q(`injected a fake window.pywebview.api (${A})`),window.dispatchEvent(new Event("pywebviewready")),q("dispatched pywebviewready")},H=async()=>{it("healthy"),await Le("late bridge")},P=async()=>{it("python-error"),await Le("python raises")},Xe=async()=>{it("envelope-error"),await Le("envelope error");const A=Me.current;if(A)try{await A.call("list_recon_runs",{}),q("list_recon_runs -> unexpectedly succeeded")}catch(G){const d=Jr(G);Z({title:"Could not load run history",body:d}),z("error"),q(`list_recon_runs -> rejected: ${d}`)}},de=()=>{z("loading"),q("simulating a 1.2s read"),Ge.current&&clearTimeout(Ge.current),Ge.current=setTimeout(()=>{Me.current&&Ne(Me.current)},1200)},et=async()=>{ce&&(delete window.pywebview,me(!1),q("removed the simulated bridge")),await Le("reset")},_e=A=>{b(A),i?.(A)},De=[{key:"supplier",header:"Supplier",width:"18%",cell:A=>A.supplier},{key:"invoice",header:"Invoice",width:"11%",id:!0,cell:A=>A.invoice},{key:"gstin",header:"GSTIN",width:"13%",id:!0,cell:A=>A.gstin},{key:"period",header:"Tax period",width:"8%",cell:A=>A.period},{key:"value2b",header:"2B value",width:"10%",align:"right",fig:!0,cell:A=>Zr(A.value2b)},{key:"books",header:"Books value",width:"10%",align:"right",fig:!0,cell:A=>Zr(A.books)},{key:"difference",header:"Difference",width:"9%",align:"right",fig:!0,cell:A=>{const G=A.value2b-A.books;return s.jsx("span",{className:G===0?"cu-tone-mute":G>0?"cu-tone-warn":"cu-tone-bad",children:bh(G)})}},{key:"status",header:"Status",width:"9%",cell:A=>s.jsxs("span",{className:"cu-pill","data-tone":Nh[A.status],children:[s.jsx("span",{className:"cu-dot","aria-hidden":"true"}),wh[A.status]]})}],O=J==="ready"?"ok":J==="mock"?"accent":"warn",Q=J==="ready"?"Desktop bridge connected":J==="mock"?"Browser mock data":"No bridge";return s.jsx("div",{className:"cu-root","data-cu-theme":v==="auto"?void 0:v,children:s.jsxs("div",{className:"cu-screen",children:[s.jsxs("header",{className:"cu-screen__head",children:[s.jsxs("div",{className:"cu-screen__titles",children:[s.jsx("p",{className:"cu-kicker",children:"Practice / reconciliation control"}),s.jsx("h1",{className:"cu-title",children:"Reconciliation foundation"}),s.jsx("p",{className:"cu-lede",children:"The React layer that the Reconciliation screen will be built on. Three primitives, the desktop bridge adapter, and the design tokens — running from the built bundle. Figures below are synthetic."})]}),s.jsxs("span",{className:"cu-pill","data-tone":O,children:[s.jsx("span",{className:"cu-dot","data-live":f==="loading"?"true":void 0,"aria-hidden":"true"}),Q]})]}),s.jsxs("div",{className:"cu-demo__bar",children:[s.jsx("span",{className:"cu-pill","data-tone":"warn",children:"Synthetic sample data"}),s.jsx("span",{className:"cu-demo__bar-sep","aria-hidden":"true"}),s.jsx("button",{type:"button",className:"cu-btn cu-btn--ghost",onClick:H,children:"Bridge arrives late"}),s.jsx("button",{type:"button",className:"cu-btn cu-btn--ghost",onClick:P,children:"Python raises"}),s.jsxs("button",{type:"button",className:"cu-btn cu-btn--ghost",onClick:Xe,children:["Returns ","{ok:false}"]}),s.jsx("button",{type:"button",className:"cu-btn cu-btn--ghost",onClick:de,children:"Slow read"}),s.jsx("button",{type:"button",className:"cu-btn cu-btn--ghost",onClick:et,children:"Reset"}),s.jsx("span",{className:"cu-demo__bar-sep","aria-hidden":"true"}),s.jsx("span",{className:"cu-section__note",children:"Theme"}),["auto","light","dark"].map(A=>s.jsx("button",{type:"button",className:"cu-btn cu-btn--ghost","aria-pressed":v===A,onClick:()=>_e(A),children:A==="auto"?"Follow shell":A==="light"?"Light":"Dark"},A))]}),s.jsxs("section",{className:"cu-section","aria-labelledby":"demo-stats",children:[s.jsxs("div",{className:"cu-section__head",children:[s.jsx("h2",{className:"cu-section__title",id:"demo-stats",children:"Stat cards"}),s.jsx("p",{className:"cu-section__note",children:"Mono figures, tabular numerals, one hairline rule. No trend sparkline."})]}),s.jsx(vc,{label:"Reconciliation summary",children:xh.map(A=>s.jsx(mc,{label:A.label,value:A.value,meta:A.meta,delta:A.delta,tone:A.tone,unit:A.unit},A.label))})]}),s.jsxs("section",{className:"cu-section","aria-labelledby":"demo-table",children:[s.jsxs("div",{className:"cu-section__head",children:[s.jsx("h2",{className:"cu-section__title",id:"demo-table",children:"Exceptions"}),s.jsx("p",{className:"cu-section__note",children:"Scroll the table: the header stays pinned, the action column never wraps."})]}),f==="error"&&y?s.jsx(oa,{variant:"error",title:y.title,body:y.body,actions:s.jsx("button",{type:"button",className:"cu-btn cu-btn--primary",onClick:()=>Me.current&&void Ne(Me.current),children:"Try again"})}):s.jsx(hc,{caption:"GSTR-2B exceptions for Aug 2026 against the purchase register",columns:De,rows:X,rowKey:A=>A.id,loading:f==="loading",loadingRows:5,maxHeight:300,minWidth:1240,actionsWidth:Rh,selectedKey:K,actions:A=>s.jsxs(s.Fragment,{children:[s.jsx("button",{type:"button",className:"cu-btn",onClick:()=>R(A.id),children:"Review"}),s.jsx("button",{type:"button",className:"cu-btn cu-btn--ghost",onClick:()=>R(A.id),children:"Hold"})]}),footer:s.jsxs("span",{children:["Showing ",s.jsx("strong",{children:xe(X.length)})," of"," ",s.jsx("strong",{children:xe(X.length)})," open exceptions · synthetic"]})})]}),s.jsxs("section",{className:"cu-section","aria-labelledby":"demo-states",children:[s.jsxs("div",{className:"cu-section__head",children:[s.jsx("h2",{className:"cu-section__title",id:"demo-states",children:"Empty and loading states"}),s.jsx("p",{className:"cu-section__note",children:"Same box in every state, so the screen does not jump when data lands."})]}),s.jsxs("div",{className:"cu-demo__grid2",children:[s.jsx(oa,{variant:"loading",title:"Loading exceptions",busyLabel:"Loading exceptions"}),s.jsx(oa,{variant:"empty",title:"No exceptions in this period",body:"Every 2B line has a matching purchase-register entry inside the 14-day tolerance. Nothing needs a decision.",actions:s.jsx("button",{type:"button",className:"cu-btn",children:"Change period"})}),s.jsx(oa,{variant:"unavailable"})]})]}),s.jsxs("section",{className:"cu-section","aria-labelledby":"demo-bridge",children:[s.jsxs("div",{className:"cu-section__head",children:[s.jsx("h2",{className:"cu-section__title",id:"demo-bridge",children:"Bridge adapter"}),s.jsxs("p",{className:"cu-section__note",children:[ce?"Simulated shell installed.":"No shell installed."," Ordering is oldest first."]})]}),s.jsxs("div",{className:"cu-demo__grid2",children:[s.jsx("div",{className:"cu-demo__log",role:"log","aria-live":"polite","aria-label":"Bridge activity",children:ue.length===0?"(no activity yet)":ue.join(`
`)}),s.jsx("div",{className:"cu-demo__log","aria-label":"Runtime diagnostics",children:Te?[`protocol: ${Te.protocol}`,`script type=module: ${Te.moduleScripts}`,`window.CAUiReact: ${Te.globalApi}`,`resources: ${Te.resources}`,`remote resources: ${Te.remoteResources}`,`bridge mode: ${J}`,`simulated shell: ${ce?"yes":"no"}`].join(`
`):"collecting…"})]})]})]})})}function ka({id:i,label:v,value:b,options:f,onChange:z,disabled:X=!1,note:M}){const K=b!=="",R=M?`${i}-note`:void 0;return s.jsxs("div",{className:"cu-field","data-applied":K||void 0,"data-disabled":X||void 0,children:[s.jsxs("label",{className:"cu-field__label",htmlFor:i,children:[s.jsx("span",{className:"cu-field__mark","aria-hidden":"true"}),v]}),s.jsx("select",{id:i,className:"cu-select",value:b,disabled:X,"aria-describedby":R,onChange:y=>z(y.target.value),children:f.map(y=>s.jsx("option",{value:y.value,disabled:y.disabled,children:y.label},y.value))}),M&&s.jsx("p",{className:"cu-field__note",id:R,children:M})]})}const Dh="11%",Uh=1360,$r={completed:{label:"Completed",full:"Completed",tone:"ok"},completed_with_exceptions:{label:"With exceptions",full:"Completed with exceptions",tone:"warn"},in_progress:{label:"In progress",full:"In progress",tone:"warn"},running:{label:"In progress",full:"Running now",tone:"warn"},queued:{label:"Queued",full:"Queued",tone:"warn"},failed:{label:"Failed",full:"Failed",tone:"bad"},cancelled:{label:"Cancelled",full:"Cancelled",tone:"muted"}};function kh(i){const v=i.completion_status||i.status,b=$r[v];if(b)return b;const f=v.replace(/_/g," ");return{label:f,full:f,tone:"muted"}}function Lt(i){return String(i.run_uuid||"").slice(0,8)||`#${i.id}`}function Wr(i){const v=i.totals?.open_exceptions;return typeof v=="number"?v:null}const Ch=[{key:"run",header:"Run",width:"8%",value:i=>i.id,render:i=>s.jsxs("span",{className:"cu-recon__run",children:[s.jsx("span",{className:"cu-id",title:i.run_uuid,children:Lt(i)}),s.jsxs("span",{className:"cu-recon__sub",children:["#",i.id]})]})},{key:"client",header:"Client / period",hint:"The client and accounting period this run belongs to",width:"15%",value:i=>i.client_name,render:i=>s.jsxs("span",{className:"cu-recon__stack",children:[s.jsx("span",{className:"cu-recon__strong",title:i.client_name,children:i.client_name||"Unnamed client"}),s.jsxs("span",{className:"cu-recon__sub",title:`${i.period_label} · FY ${i.financial_year}`,children:[i.period_label||"—"," · FY ",i.financial_year||"—"]})]})},{key:"type",header:"Type",hint:"Which two sources this run compared",width:"16%",cellClass:"cu-recon__type",value:i=>i.workflow_label,render:i=>s.jsx("span",{title:i.workflow_label,children:i.workflow_label||"—"})},{key:"when",header:"When",hint:"When the run was started",width:"9%",value:i=>i.created_at??"",render:i=>s.jsxs("span",{className:"cu-recon__stack",children:[s.jsx("span",{className:"cu-recon__when",children:Sh(i.created_at)}),s.jsx("span",{className:"cu-recon__sub",children:yh(i.created_at)})]})},{key:"records",header:"Records",hint:"Rows read from both sources",width:"8%",align:"right",fig:!0,value:i=>i.totals?.records_processed??null,render:i=>xe(i.totals?.records_processed)},{key:"matched",header:"Matched",hint:"Records tied out to the other source",width:"8%",align:"right",fig:!0,value:i=>i.totals?.matched_records??null,render:i=>s.jsx("span",{className:Number(i.totals?.matched_records??0)>0?"cu-tone-ok":"cu-tone-mute",children:xe(i.totals?.matched_records)})},{key:"unmatched",header:"Unmatched",hint:"Records with no counterpart; still visible, never discarded",width:"8%",align:"right",fig:!0,value:i=>i.totals?.unmatched_records??null,render:i=>s.jsx("span",{className:Number(i.totals?.unmatched_records??0)>0?"cu-tone-bad":"cu-tone-mute",children:xe(i.totals?.unmatched_records)})},{key:"exceptions",header:"Open exc.",hint:"Exceptions from this run that still need a person",width:"8%",align:"right",fig:!0,value:Wr,render:i=>{const v=Wr(i);return v===null?s.jsx("span",{className:"cu-tone-mute",children:"—"}):s.jsx("span",{className:v>0?"cu-tone-warn":"cu-tone-mute",children:xe(v)})}},{key:"status",header:"Status",width:"9%",value:i=>i.completion_status||i.status,render:i=>{const v=kh(i);return s.jsxs("span",{className:"cu-pill","data-tone":v.tone==="muted"?void 0:v.tone,title:v.full,children:[s.jsx("span",{className:"cu-dot","aria-hidden":"true"}),v.label]})}}];function Hh(){return Ch.map(i=>({key:i.key,header:i.header,hint:i.hint,width:i.width,align:i.align,fig:i.fig,id:i.id,cell:v=>s.jsx("span",{className:i.cellClass?`${i.cellClass} cu-recon__cell`:"cu-recon__cell",children:i.render(v)})}))}const Bh="Actions",qh=["open","investigating","assigned","reopened"],Fr=["resolved","approved","timing_difference","approved_adjustment","closed"],Pr={clients:[{id:1,name:"Kara Textiles Pvt Ltd",gstin:"29AAECK1234F1Z8"},{id:2,name:"Nandi Precision Works",gstin:"29AABCN7788P1Z2"},{id:3,name:"Sahyadri Foods LLP",gstin:"29AAFCS4455Q1ZL"}],periods:[{id:101,label:"Sep 2026",client_id:1,client_name:"Kara Textiles Pvt Ltd",financial_year:"2026-27",file_count:3},{id:102,label:"Aug 2026",client_id:1,client_name:"Kara Textiles Pvt Ltd",financial_year:"2026-27",file_count:4},{id:103,label:"Aug 2026",client_id:2,client_name:"Nandi Precision Works",financial_year:"2026-27",file_count:2},{id:104,label:"Jul 2026",client_id:3,client_name:"Sahyadri Foods LLP",financial_year:"2026-27",file_count:2},{id:105,label:"Feb 2026",client_id:1,client_name:"Kara Textiles Pvt Ltd",financial_year:"2025-26",file_count:5}],financial_years:["2026-27","2025-26"],workflows:[{id:"gst_2b_purchase_register",label:"GSTR-2B vs Purchase Register",group:"GST"},{id:"gst_2b_invoices",label:"GSTR-2B vs Purchase Invoices",group:"GST"},{id:"invoices_purchase_register",label:"Purchase Invoices vs Purchase Register",group:"Purchase"},{id:"gstr_1_sales_register",label:"GSTR-1 vs Sales Register",group:"GST"},{id:"bank_accounting",label:"Bank Statement vs Accounting Ledger",group:"Banking"},{id:"vendor_statement_purchase_ledger",label:"Vendor Statement vs Purchase Ledger",group:"Vendor"},{id:"gl_subledger",label:"General Ledger vs Sub-ledger",group:"GL"}],source_files:[{id:501,name:"GSTR-2B_Sep-2026.xlsx",period_id:101},{id:502,name:"Purchase-Register_Sep-2026.xlsx",period_id:101},{id:503,name:"GSTR-2B_Aug-2026.xlsx",period_id:102},{id:504,name:"Purchase-Register_Aug-2026.xlsx",period_id:102},{id:505,name:"GSTR-2B_Aug-2026_Nandi.xlsx",period_id:103},{id:506,name:"Sales-Register_Jul-2026.xlsx",period_id:104},{id:507,name:"GSTR-2B_Feb-2026.xlsx",period_id:105}],run_statuses:["queued","running","completed","failed","cancelled"],exception_statuses:[...qh,...Fr]};function Yh(i){const v=(i*2654435761%4294967294).toString(16).padStart(8,"0");return`${v}-${v.slice(0,4)}-4${v.slice(4,7)}-a${v.slice(1,4)}-${v}${v.slice(0,4)}`}function Ct(i){return{run_uuid:Yh(i.id),actor:"local user",progress:100,ruleset_version:3,...i}}const Gh=[Ct({id:4127,client_id:1,client_name:"Kara Textiles Pvt Ltd",period_id:101,period_label:"Sep 2026",financial_year:"2026-27",workflow_id:"gst_2b_purchase_register",workflow_label:"GSTR-2B vs Purchase Register",status:"completed",completion_status:"completed_with_exceptions",created_at:"2026-12-09T09:41:12",completed_at:"2026-12-09T09:41:36",totals:{records_processed:7412,matched_records:6918,unmatched_records:388,duplicate_records:12,amount_discrepancies:21,open_exceptions:37,total_exceptions:64,match_rate:93.33},exception_counts:{open:22,investigating:9,assigned:6,resolved:20,approved:7},mock_exception_statuses:["open","investigating","assigned","resolved","approved"],mock_source_file_id:501}),Ct({id:4126,client_id:1,client_name:"Kara Textiles Pvt Ltd",period_id:101,period_label:"Sep 2026",financial_year:"2026-27",workflow_id:"gstr_1_sales_register",workflow_label:"GSTR-1 vs Sales Register",status:"completed",completion_status:"completed",created_at:"2026-12-09T09:38:02",completed_at:"2026-12-09T09:38:19",totals:{records_processed:3210,matched_records:3210,unmatched_records:0,duplicate_records:0,amount_discrepancies:0,open_exceptions:0,total_exceptions:0,match_rate:100},exception_counts:{},mock_exception_statuses:[],mock_source_file_id:502}),Ct({id:4125,client_id:1,client_name:"Kara Textiles Pvt Ltd",period_id:102,period_label:"Aug 2026",financial_year:"2026-27",workflow_id:"gst_2b_purchase_register",workflow_label:"GSTR-2B vs Purchase Register",status:"completed",completion_status:"completed_with_exceptions",created_at:"2026-12-08T17:12:44",completed_at:"2026-12-08T17:13:10",totals:{records_processed:7140,matched_records:6491,unmatched_records:512,duplicate_records:0,amount_discrepancies:18,open_exceptions:44,total_exceptions:58,match_rate:90.91},exception_counts:{open:30,investigating:14,resolved:14},mock_exception_statuses:["open","investigating","resolved"],mock_source_file_id:503}),Ct({id:4124,client_id:2,client_name:"Nandi Precision Works",period_id:103,period_label:"Aug 2026",financial_year:"2026-27",workflow_id:"gst_2b_invoices",workflow_label:"GSTR-2B vs Purchase Invoices",status:"completed",completion_status:"completed_with_exceptions",created_at:"2026-12-08T16:02:11",completed_at:"2026-12-08T16:02:48",totals:{records_processed:2864,matched_records:2501,unmatched_records:301,duplicate_records:4,amount_discrepancies:9,open_exceptions:23,total_exceptions:31,match_rate:87.32},exception_counts:{open:15,assigned:8,approved:8},mock_exception_statuses:["open","assigned","approved"],mock_source_file_id:505}),Ct({id:4123,client_id:3,client_name:"Sahyadri Foods LLP",period_id:104,period_label:"Jul 2026",financial_year:"2026-27",workflow_id:"vendor_statement_purchase_ledger",workflow_label:"Vendor Statement vs Purchase Ledger",status:"completed",completion_status:"completed",created_at:"2026-12-08T11:25:36",completed_at:"2026-12-08T11:25:58",totals:{records_processed:1204,matched_records:1204,unmatched_records:0,duplicate_records:0,amount_discrepancies:0,open_exceptions:0,total_exceptions:0,match_rate:100},exception_counts:{},mock_exception_statuses:[],mock_source_file_id:506}),Ct({id:4122,client_id:1,client_name:"Kara Textiles Pvt Ltd",period_id:101,period_label:"Sep 2026",financial_year:"2026-27",workflow_id:"bank_accounting",workflow_label:"Bank Statement vs Accounting Ledger",status:"running",completion_status:"in_progress",created_at:"2026-12-09T10:02:19",progress:62,totals:{records_processed:0,matched_records:0,unmatched_records:0},exception_counts:{},mock_exception_statuses:[],mock_source_file_id:502}),Ct({id:4121,client_id:2,client_name:"Nandi Precision Works",period_id:103,period_label:"Aug 2026",financial_year:"2026-27",workflow_id:"gl_subledger",workflow_label:"General Ledger vs Sub-ledger",status:"failed",completion_status:"failed",created_at:"2026-12-08T15:47:03",completed_at:"2026-12-08T15:47:09",error_message:"The sub-ledger export has no account code column.",totals:{},exception_counts:{},mock_exception_statuses:[],mock_source_file_id:505}),Ct({id:4120,client_id:1,client_name:"Kara Textiles Pvt Ltd",period_id:105,period_label:"Feb 2026",financial_year:"2025-26",workflow_id:"gst_2b_purchase_register",workflow_label:"GSTR-2B vs Purchase Register",status:"completed",completion_status:"completed_with_exceptions",created_at:"2026-12-07T18:31:50",completed_at:"2026-12-07T18:32:21",totals:{records_processed:6980,matched_records:6102,unmatched_records:878,duplicate_records:6,amount_discrepancies:14,open_exceptions:51,total_exceptions:72,match_rate:87.42},exception_counts:{open:33,investigating:18,resolved:21},mock_exception_statuses:["open","investigating","resolved"],mock_source_file_id:507}),Ct({id:4119,client_id:3,client_name:"Sahyadri Foods LLP",period_id:104,period_label:"Jul 2026",financial_year:"2026-27",workflow_id:"invoices_purchase_register",workflow_label:"Purchase Invoices vs Purchase Register",status:"cancelled",completion_status:"cancelled",created_at:"2026-12-07T14:08:27",totals:{},exception_counts:{},mock_exception_statuses:[],mock_source_file_id:506}),Ct({id:4118,client_id:1,client_name:"Kara Textiles Pvt Ltd",period_id:102,period_label:"Aug 2026",financial_year:"2026-27",workflow_id:"invoices_purchase_register",workflow_label:"Purchase Invoices vs Purchase Register",status:"completed",completion_status:"completed",created_at:"2026-12-07T09:14:12",completed_at:"2026-12-07T09:14:40",totals:{records_processed:5320,matched_records:5298,unmatched_records:22,duplicate_records:0,amount_discrepancies:2,open_exceptions:0,total_exceptions:6,match_rate:99.59},exception_counts:{resolved:6},mock_exception_statuses:["resolved"],mock_source_file_id:504})];function Lh(i){let v=0;for(const[b,f]of Object.entries(i??{}))Fr.includes(b)||(v+=Number(f)||0);return v}function Xt(i){return i==null?"":String(i)}function Ir(i){return Gh.filter(v=>!(Xt(i.client_id)&&Xt(i.client_id)!==Xt(v.client_id)||Xt(i.period_id)&&Xt(i.period_id)!==Xt(v.period_id)||i.financial_year&&i.financial_year!==v.financial_year||i.workflow_id&&i.workflow_id!==v.workflow_id||Xt(i.source_file_id)&&Xt(i.source_file_id)!==Xt(v.mock_source_file_id)||i.run_status&&i.run_status!==v.status||i.exception_status&&!v.mock_exception_statuses.includes(i.exception_status)))}function es(i){const v=new Map;for(const f of i){if(f.status!=="completed")continue;const z=`${f.period_id}|${f.workflow_id}`;v.has(z)||v.set(z,f)}const b={total_runs:i.length,records_processed:0,matched_records:0,unmatched_records:0,requires_investigation:0,duplicate_records:0,amount_discrepancies:0,match_rate:0,mixed_currencies:!1,total_currency:"INR",open_exceptions:0,unresolved_exception_value:0,completion_counts:{}};for(const f of i){const z=f.completion_status||f.status;b.completion_counts[z]=(b.completion_counts[z]??0)+1}for(const f of v.values()){const z=f.totals??{};b.records_processed+=Number(z.records_processed??0),b.matched_records+=Number(z.matched_records??0),b.unmatched_records+=Number(z.unmatched_records??0),b.duplicate_records+=Number(z.duplicate_records??0),b.amount_discrepancies+=Number(z.amount_discrepancies??0),b.requires_investigation+=Lh(f.exception_counts)}return b.open_exceptions=b.requires_investigation,b.match_rate=b.records_processed?Math.round(b.matched_records/b.records_processed*1e4)/100:0,b}function Xh(i){const v=Ir(i);return{generated_at:new Date().toISOString(),metrics:es(v),recent_runs:v.slice(0,12).map(ts),outstanding_exceptions:[],exception_categories:[],filters:Pr}}function Qh(i){const v=Ir(i);return{runs:v.map(ts),total:v.length,page:1,page_size:50,pages:1}}function ts(i){const{mock_exception_statuses:v,mock_source_file_id:b,...f}=i;return f}function Zh(i,v){const b=new Error(v);return b.name=i,b}const Vh=i=>new Promise(v=>setTimeout(v,i));function Kh(i={}){const v=i.state??"ready",b=async()=>{if(v==="slow"&&await Vh(1400),v==="error")throw Zh("RuntimeError","the reconciliation database is locked by another process.")};return{get_recon_control_centre:async f=>(await b(),v==="envelope"?{ok:!1,error:"Could not load the reconciliation control centre."}:v==="empty"?{ok:!0,generated_at:new Date().toISOString(),metrics:es([]),recent_runs:[],outstanding_exceptions:[],exception_categories:[],filters:Pr}:{ok:!0,...Xh(f??{})}),list_recon_runs:async f=>(await b(),v==="envelope"?{ok:!1,error:"Could not load reconciliation history."}:v==="empty"?{ok:!0,runs:[],total:0,page:1,page_size:50,pages:1}:{ok:!0,...Qh(f??{})}),export_recon_run:async f=>(await b(),{ok:!0,export:{xlsx:`C:\\Users\\Public\\Documents\\CA Unpacker\\exports\\Reconciliation-run-${String(f)}.xlsx`}})}}const pc=typeof window>"u"?new URLSearchParams:new URLSearchParams(window.location.search),as=typeof window<"u"&&window.__CA_REACT_DEMO__===!0,Jh=["ready","empty","slow","error","envelope"];function $h(){const i=pc.get("state");return Jh.includes(i??"")?i:"ready"}const ns=as&&pc.get("bridge")!=="none"?Kh({state:$h()}):!1,ls=as?300:1e4;function Wh(){const i=pc.get("theme");return i==="light"||i==="dark"?i:"auto"}const Fh=["client_id","financial_year","period_id","workflow_id","source_file_id","run_status","exception_status"],gc={client_id:"",financial_year:"",period_id:"",workflow_id:"",source_file_id:"",run_status:"",exception_status:""},us={client_id:"Client",financial_year:"Financial year",period_id:"Period",workflow_id:"Type",source_file_id:"Source document",run_status:"Run status",exception_status:"Exception status"};function Ph(i){return Fh.some(v=>{const b=i[v];return b!==""&&b!==void 0&&b!==null})}function cs(i){return i?i.replace(/_/g," ").replace(/^./,v=>v.toUpperCase()):"—"}function Ih(i){return $r[i]?.full??cs(i)}function is(i){return i instanceof sa?i.code==="service-error"?`The desktop service reported a failure. ${i.message}`:i.message:i instanceof un||i instanceof Error?i.message:String(i)}function em(i){const v=i.split(/[\\/]/);return v[v.length-1]||i}function tm({rows:i,columns:v,loading:b,empty:f,footer:z,actions:X}){return s.jsx(hc,{caption:"Reconciliation runs in the current scope",columns:v,rows:i,rowKey:M=>String(M.id),actions:X,actionsHeader:Bh,actionsWidth:Dh,minWidth:Uh,maxHeight:310,loading:b,loadingRows:7,empty:f,footer:z})}function am(i){const v=Number(i.match_rate||0);return[{label:"Reconciliation runs",value:xe(i.total_runs),meta:"persisted runs in this scope",tone:"neutral",title:`${xe(i.total_runs)} runs match the current filters`},{label:"Records processed",value:xe(i.records_processed),meta:"latest run per period and type",tone:"neutral",title:`${xe(i.records_processed)} rows read from both sources`},{label:"Matched",value:xe(i.matched_records),meta:"exact, strong and reviewed",tone:i.matched_records>0?"ok":"neutral",title:`${xe(i.matched_records)} records tied out`},{label:"Unmatched",value:xe(i.unmatched_records),meta:"still visible, never discarded",tone:i.unmatched_records>0?"bad":"neutral",title:`${xe(i.unmatched_records)} records with no counterpart`},{label:"Requires investigation",value:xe(i.requires_investigation),meta:"open exception positions",tone:i.requires_investigation>0?"warn":"neutral",title:`${xe(i.requires_investigation)} exceptions still need a person`},{label:"Duplicate records",value:xe(i.duplicate_records),meta:i.duplicate_records>0?"identical copies in the source":"none found",tone:i.duplicate_records>0?"bad":"neutral",title:`${xe(i.duplicate_records)} duplicate records`},{label:"Amount discrepancies",value:xe(i.amount_discrepancies),meta:"amount and part-payment exceptions",tone:i.amount_discrepancies>0?"warn":"neutral",title:`${xe(i.amount_discrepancies)} amount exceptions`},{label:"Match rate",value:Vr(v,1),meta:"matched ÷ processed",tone:v>=80?"ok":v>0?"warn":"neutral",title:`${Vr(v,2)} of processed records matched`}]}function nm({label:i}){return s.jsxs("article",{className:"cu-stat cu-recon__stat-skeleton","aria-hidden":"true",children:[s.jsxs("p",{className:"cu-stat__label",children:[s.jsx("span",{className:"cu-stat__mark"}),i]}),s.jsx("p",{className:"cu-stat__figure",children:s.jsx("span",{className:"cu-skeleton__bar cu-skeleton__bar--figure"})}),s.jsx("div",{className:"cu-stat__foot",children:s.jsx("span",{className:"cu-skeleton__bar cu-skeleton__bar--row"})})]})}const lm=["Reconciliation runs","Records processed","Matched","Unmatched","Requires investigation","Duplicate records","Amount discrepancies","Match rate"];function um({onRunAction:i}){const[v]=Y.useState(Wh),[b,f]=Y.useState(null),[z,X]=Y.useState(null),[M,K]=Y.useState(gc),[R,y]=Y.useState(1),[Z,J]=Y.useState("loading"),[ae,ue]=Y.useState(!1),[he,ce]=Y.useState(null),[me,Te]=Y.useState(null),[fe,Me]=Y.useState(null),[Ge,q]=Y.useState(null),[Ne,Le]=Y.useState(null),[it,H]=Y.useState(0),P=Y.useRef(0),Xe=Y.useRef(!1);Y.useEffect(()=>{let E=!0;return Vl({timeoutMs:ls,mock:ns}).then(I=>{E&&(f(I),X(I.mode))}),()=>{E=!1}},[]),Y.useEffect(()=>{if(z==="absent")return qr(()=>{Vl({timeoutMs:ls,mock:ns}).then(E=>{f(E),X(E.mode)})})},[z]),Y.useEffect(()=>{if(!b||b.mode==="absent")return;const E=++P.current;ue(!0),(async()=>{try{const[I,Be]=await Promise.all([b.call("get_recon_control_centre",M),b.call("list_recon_runs",{...M,page:R,page_size:50})]);if(E!==P.current)return;const tt=(I.recent_runs??[]).find(at=>at.period_id);if(!Xe.current&&!Ph(M)&&tt){Xe.current=!0,K(at=>({...at,client_id:tt.client_id?String(tt.client_id):"",period_id:String(tt.period_id)}));return}Xe.current=!0,Te(I),Me(Be),ce(null),J("ready")}catch(I){if(E!==P.current)return;Te(null),Me(null),ce({title:"Could not load the reconciliation position",body:is(I)}),J("error")}finally{E===P.current&&ue(!1)}})()},[b,M,R,it]);const de=me?.filters,et=me?.metrics,_e=Z==="loading",De=z==="absent",O=Y.useMemo(()=>[{value:"",label:"All clients"},...(de?.clients??[]).map(E=>({value:String(E.id),label:E.name}))],[de]),Q=Y.useMemo(()=>{const E=(de?.periods??[]).filter(I=>!M.client_id||String(I.client_id)===String(M.client_id));return[{value:"",label:"All periods"},...E.map(I=>({value:String(I.id),label:`${I.label} · ${I.client_name}`+(I.file_count===0?" · no documents":"")}))]},[de,M.client_id]),A=Y.useMemo(()=>[{value:"",label:"All financial years"},...(de?.financial_years??[]).map(E=>({value:E,label:`FY ${E}`}))],[de]),G=Y.useMemo(()=>[{value:"",label:"All reconciliation types"},...(de?.workflows??[]).map(E=>({value:E.id,label:E.label}))],[de]),d=Y.useMemo(()=>{const E=(de?.source_files??[]).filter(I=>!M.period_id||!I.period_id||String(I.period_id)===String(M.period_id));return[{value:"",label:"All source documents"},...E.map(I=>({value:String(I.id),label:I.name}))]},[de,M.period_id]),N=Y.useMemo(()=>[{value:"",label:"All run statuses"},...(de?.run_statuses??[]).map(E=>({value:E,label:Ih(E)}))],[de]),B=Y.useMemo(()=>[{value:"",label:"Any exception status"},...(de?.exception_statuses??[]).map(E=>({value:E,label:cs(E)}))],[de]),D=Y.useMemo(()=>{const E=(tt,at)=>tt.find($n=>$n.value===at)?.label??at,I=[],Be={client_id:O,financial_year:A,period_id:Q,workflow_id:G,source_file_id:d,run_status:N,exception_status:B};for(const tt of Object.keys(gc)){const at=M[tt];if(at===""||at===void 0||at===null)continue;const $n=String(at);I.push({key:tt,valueLabel:E(Be[tt]??[],$n)})}return I},[M,O,A,Q,G,d,N,B]),j=Y.useMemo(()=>(de?.periods??[]).find(E=>String(E.id)===String(M.period_id??"")),[de,M.period_id]),$=Y.useMemo(()=>(de?.clients??[]).find(E=>String(E.id)===String(M.client_id??"")),[de,M.client_id])?.name??(j?j.client_name:"All clients"),Qe=!M.client_id&&!j,re=j?.label??"All periods",Ee=(de?.workflows??[]).find(E=>E.id===M.workflow_id)?.label??"All reconciliation types",ve=M.financial_year||j?.financial_year||"All years",$e=fe?.total??0,Qt=fe?.pages??1,bt=fe?.page??R,ft=Y.useCallback((E,I)=>{K(Be=>{const tt={...Be,[E]:I};return E==="client_id"&&String(Be.client_id)!==I&&(tt.period_id=""),tt}),y(1),q(null)},[]),fa=Y.useCallback(()=>{K({...gc}),y(1),q(null)},[]),Zt=Y.useCallback(()=>{ce(null),me||J("loading"),H(E=>E+1)},[me]),cn=Y.useCallback((E,I)=>{if(i)return i(E,I);const Be=new CustomEvent("ca:recon-run",{detail:{action:E,runId:I.id,runUuid:I.run_uuid},cancelable:!0});return!window.dispatchEvent(Be)},[i]),Ca=Y.useCallback((E,I)=>{const Be=Lt(I);if(!cn(E,I)){q({tone:"neutral",text:E==="audit"?`The audit trail for run ${Be} lives in the run workbench, which is a separate screen and is not converted yet. Nothing changed here.`:`Run ${Be} is ready to open. The run workbench is a separate screen and is not converted yet, so nothing changed here.`});return}q({tone:"ok",text:E==="audit"?`Audit trail for run ${Be} requested from the workbench.`:`Run ${Be} sent to the workbench.`})},[cn]),Kn=Y.useCallback(async E=>{if(b){Le(E.id),q(null);try{const Be=(await b.call("export_recon_run",E.id))?.export?.xlsx??"";q({tone:"ok",text:Be?`Export written: ${em(Be)}`:`Export written for run ${Lt(E)}.`})}catch(I){q({tone:"bad",text:`The export did not run. ${is(I)}`})}finally{Le(null)}}},[b]),Jn=v==="auto"?void 0:v,rn=z==="ready"?{tone:"ok",text:"Desktop service connected"}:z==="mock"?{tone:"warn",text:"Mock data — desktop service not attached"}:z==="absent"?{tone:"warn",text:"No desktop service"}:{tone:"neutral",text:"Connecting to the desktop service…"},yc=Y.useMemo(()=>Hh(),[]),Sc=s.jsx(oa,{variant:"empty",title:D.length>0?"No runs match these filters":"No reconciliation has been run yet",body:D.length>0?"Nothing in this scope has a persisted run. Clear the filters to see the rest of the practice.":"Process the source documents for a period, then run a reconciliation. Every run is saved with a snapshot of the rules and the values it read.",actions:D.length>0?s.jsx("button",{type:"button",className:"cu-btn",onClick:fa,children:"Clear filters"}):void 0});return s.jsx("div",{className:"cu-root cu-recon","data-cu-theme":Jn,"data-bridge-mode":z??"connecting","data-state":Z,children:s.jsxs("div",{className:"cu-screen",children:[s.jsxs("header",{className:"cu-screen__head",children:[s.jsxs("div",{className:"cu-screen__titles",children:[s.jsx("p",{className:"cu-kicker",children:"Practice / Reconciliation"}),s.jsx("h1",{className:"cu-title",children:"Reconciliation control centre"}),s.jsx("p",{className:"cu-lede",children:"Which runs exist, what they matched and what still needs a person. Every figure below is limited to the client, period and type named in the scope strip."})]}),s.jsxs("div",{className:"cu-recon__head-actions",children:[s.jsxs("span",{className:"cu-pill","data-tone":rn.tone,children:[s.jsx("span",{className:"cu-dot","data-live":!De&&(z===null||_e)?"true":void 0,"aria-hidden":"true"}),rn.text]}),!De&&s.jsx("button",{type:"button",className:"cu-btn",onClick:Zt,disabled:_e||ae,"aria-label":"Refresh the reconciliation figures",children:"Refresh"})]})]}),z==="mock"&&s.jsxs("div",{className:"cu-recon__mock",role:"note",children:[s.jsx("span",{className:"cu-pill","data-tone":"warn",children:"Mock data"}),s.jsx("p",{children:"This page is running in a browser, so the desktop service is not attached. Every client, amount and run shown here is synthetic sample data — not a client’s books."})]}),De?s.jsx(oa,{variant:"unavailable",title:"This screen needs the desktop app",body:"The reconciliation service is not attached to this page, so no figures can be read. Open the desktop app to use the control centre."}):Z==="error"&&he?s.jsx(oa,{variant:"error",title:he.title,body:he.body,actions:s.jsxs(s.Fragment,{children:[s.jsx("button",{type:"button",className:"cu-btn cu-btn--primary",onClick:Zt,children:"Try again"}),D.length>0&&s.jsx("button",{type:"button",className:"cu-btn",onClick:fa,children:"Clear filters"})]})}):s.jsxs(s.Fragment,{children:[s.jsxs("section",{className:"cu-scope","aria-labelledby":"recon-scope-title",children:[s.jsxs("div",{className:"cu-scope__head",children:[s.jsx("h2",{className:"cu-scope__title",id:"recon-scope-title",children:"Scope"}),s.jsx("span",{className:"cu-pill","data-tone":D.length>0?"accent":"warn",children:D.length>0?`${D.length} filter${D.length===1?"":"s"} applied`:"All clients, all years"}),ae&&!_e&&s.jsx("span",{className:"cu-scope__busy",role:"status",children:"Updating…"})]}),s.jsxs("dl",{className:"cu-scope__grid",children:[s.jsxs("div",{className:"cu-scope__item","data-emphasis":Qe&&$e>0||void 0,children:[s.jsx("dt",{children:"Client"}),s.jsx("dd",{title:$,children:_e?"Reading scope…":$})]}),s.jsxs("div",{className:"cu-scope__item",children:[s.jsx("dt",{children:"Period"}),s.jsx("dd",{title:re,children:_e?"—":re})]}),s.jsxs("div",{className:"cu-scope__item",children:[s.jsx("dt",{children:"Reconciliation type"}),s.jsx("dd",{title:Ee,children:_e?"—":Ee})]}),s.jsxs("div",{className:"cu-scope__item",children:[s.jsx("dt",{children:"Financial year"}),s.jsx("dd",{title:ve,children:_e?"—":ve==="All years"?"All years":`FY ${ve}`})]})]}),Qe&&$e>0&&s.jsxs("p",{className:"cu-scope__warn",children:[s.jsx(Xr,{size:14}),"These figures combine every client. Choose one client to see a single set of books."]})]}),s.jsxs("section",{className:"cu-filterbar","aria-labelledby":"recon-filters-title",children:[s.jsxs("div",{className:"cu-filterbar__head",children:[s.jsxs("div",{className:"cu-filterbar__title",children:[s.jsx("h2",{id:"recon-filters-title",children:"Filters"}),s.jsx("p",{className:"cu-filterbar__state",children:D.length===0?"No filters applied — every client, period and type is included.":"Narrowed view. Remove a chip below to widen it."})]}),s.jsx("button",{type:"button",className:"cu-btn",onClick:fa,disabled:D.length===0,children:"Clear all filters"})]}),s.jsxs("div",{className:"cu-filterbar__grid",children:[s.jsx(ka,{id:"recon-filter-client",label:"Client",value:String(M.client_id??""),options:O,onChange:E=>ft("client_id",E)}),s.jsx(ka,{id:"recon-filter-fy",label:"Financial year",value:String(M.financial_year??""),options:A,onChange:E=>ft("financial_year",E)}),s.jsx(ka,{id:"recon-filter-period",label:"Period",value:String(M.period_id??""),options:Q,onChange:E=>ft("period_id",E)}),s.jsx(ka,{id:"recon-filter-type",label:"Reconciliation type",value:String(M.workflow_id??""),options:G,onChange:E=>ft("workflow_id",E)}),s.jsx(ka,{id:"recon-filter-source",label:"Source document",value:String(M.source_file_id??""),options:d,onChange:E=>ft("source_file_id",E)}),s.jsx(ka,{id:"recon-filter-run-status",label:"Run status",value:String(M.run_status??""),options:N,onChange:E=>ft("run_status",E)}),s.jsx(ka,{id:"recon-filter-exception-status",label:"Exception status",value:String(M.exception_status??""),options:B,onChange:E=>ft("exception_status",E)})]}),D.length>0&&s.jsxs("div",{className:"cu-filterbar__applied",children:[s.jsx("span",{className:"cu-filterbar__applied-label",children:"Applied"}),s.jsx("ul",{className:"cu-chips",children:D.map(E=>s.jsx("li",{children:s.jsxs("button",{type:"button",className:"cu-chip",onClick:()=>ft(E.key,""),"aria-label":`Remove filter: ${us[E.key]} is ${E.valueLabel}`,children:[s.jsx("span",{className:"cu-chip__key",children:us[E.key]}),s.jsx("span",{className:"cu-chip__value",children:E.valueLabel}),s.jsx("span",{className:"cu-chip__x","aria-hidden":"true",children:"×"})]})},E.key))})]})]}),s.jsxs("section",{"aria-labelledby":"recon-position-title","aria-busy":_e||void 0,children:[s.jsxs("div",{className:"cu-section__head",children:[s.jsx("h2",{className:"cu-section__title",id:"recon-position-title",children:"Position"}),s.jsx("p",{className:"cu-section__note",children:_e?"Reading the latest run from this PC…":et?`Latest completed run per period and type · updated ${Kr(me?.generated_at)}`:"No figures yet"})]}),s.jsxs("div",{className:"cu-recon__kpis",children:[s.jsx(vc,{label:"Reconciliation position for the current scope",children:_e||!et?lm.map(E=>s.jsx(nm,{label:E},E)):am(et).map(E=>s.jsx(mc,{label:E.label,value:E.value,meta:E.meta,tone:E.tone,title:E.title},E.label))}),_e&&s.jsx("span",{className:"cu-visually-hidden",children:"Loading the reconciliation position"})]})]}),s.jsxs("section",{"aria-labelledby":"recon-runs-title","aria-busy":_e||void 0,children:[s.jsxs("div",{className:"cu-section__head",children:[s.jsx("h2",{className:"cu-section__title",id:"recon-runs-title",children:"Reconciliation runs"}),s.jsx("p",{className:"cu-section__note",children:_e?"Reading run history…":$e===0?"No runs in this scope":`${xe($e)} run${$e===1?"":"s"} in scope · newest first`})]}),s.jsx(tm,{rows:fe?.runs??[],columns:yc,loading:_e,empty:Sc,actions:E=>s.jsxs(s.Fragment,{children:[s.jsx("button",{type:"button",className:"cu-btn cu-btn--ghost cu-recon__act",onClick:()=>Ca("open",E),"aria-label":`Open run ${Lt(E)}`,title:`Open run ${Lt(E)}`,children:"Open"}),s.jsx("button",{type:"button",className:"cu-btn cu-btn--ghost cu-recon__act",onClick:()=>Ca("audit",E),"aria-label":`Audit trail for run ${Lt(E)}`,title:`Audit trail for run ${Lt(E)}`,children:"Audit"}),s.jsx("button",{type:"button",className:"cu-btn cu-btn--ghost cu-recon__act",onClick:()=>void Kn(E),disabled:Ne===E.id,"aria-busy":Ne===E.id||void 0,"aria-label":`Export run ${Lt(E)} to Excel`,title:`Export run ${Lt(E)} to Excel`,children:"Export"})]}),footer:_e?s.jsx("span",{children:"Reading run history from this PC…"}):s.jsxs(s.Fragment,{children:[s.jsxs("span",{children:["Showing ",s.jsx("strong",{children:xe((fe?.runs??[]).length)})," of"," ",s.jsx("strong",{children:xe($e)})," runs",fe?.runs?.[0]?s.jsxs(s.Fragment,{children:[" ","· newest ",Kr(fe.runs[0].created_at)]}):null]}),s.jsxs("span",{className:"cu-recon__pager",children:[s.jsx("button",{type:"button",className:"cu-btn cu-btn--ghost cu-recon__act",onClick:()=>y(E=>Math.max(1,E-1)),disabled:bt<=1,children:"Previous"}),s.jsxs("span",{className:"cu-recon__page",children:["Page ",bt," of ",Qt]}),s.jsx("button",{type:"button",className:"cu-btn cu-btn--ghost cu-recon__act",onClick:()=>y(E=>Math.min(Qt,E+1)),disabled:bt>=Qt,children:"Next"})]})]})}),Ge&&s.jsx("p",{className:"cu-recon__notice","data-tone":Ge.tone,role:"status","aria-live":"polite",children:Ge.text})]})]}),s.jsxs("footer",{className:"cu-recon__foot",children:[s.jsx("span",{children:"Read-only. Reconciliation never edits a source record — every decision is recorded separately."}),s.jsx("span",{children:me?.metrics?`${xe(me.metrics.total_runs)} runs · ${xe(me.metrics.open_exceptions??me.metrics.requires_investigation)} open exceptions${z==="mock"?" · synthetic demo data":""}`:null})]})]})})}const _c={demo:jh,recon:um};function rs(i){return Object.prototype.hasOwnProperty.call(_c,i)}const ss="ca-unpacker-react-styles";function os(i=document){if(i.getElementById(ss))return;const v=i.createElement("style");v.id=ss,v.setAttribute("data-ca-react","styles"),v.textContent=`${ch}
${ih}
${rh}`,i.head.append(v)}const bc=new WeakMap;function cm(i){if(typeof i!="string")return i;const v=i.startsWith("#")?i.slice(1):i,b=document.getElementById(v);if(!b)throw new Error(`[ca-react] No element with id "${v}". The screen was not mounted.`);return b}function fs({target:i,screen:v}){const b=cm(i),f=_c[v];if(!f)throw new Error(`[ca-react] Unknown screen "${v}".`);bc.get(b)?.unmount(),os();const z=uh.createRoot(b);z.render(s.jsx(f,{})),b.setAttribute("data-ca-react-mounted",v);const X={element:b,screen:v,root:z,unmount:()=>{b.removeAttribute("data-ca-react-mounted"),bc.delete(b),z.unmount()}};return bc.set(b,X),X}function ds(i=document){const v=i.querySelectorAll("[data-ca-react-screen]"),b=[];return v.forEach(f=>{if(f.hasAttribute("data-ca-react-mounted"))return;const z=f.getAttribute("data-ca-react-screen")??"";if(!rs(z)){console.warn(`[ca-react] Unknown screen "${z}"; skipped.`);return}try{b.push(fs({target:f,screen:z}))}catch(X){console.error("[ca-react] Screen failed to mount.",X)}}),b}const im="0.1.0";function hs(){ds()}return document.readyState==="loading"?document.addEventListener("DOMContentLoaded",hs,{once:!0}):hs(),He.BridgeCallError=sa,He.BridgeUnavailableError=un,He.DataTable=hc,He.SCREENS=_c,He.StatCard=mc,He.StatRow=vc,He.StateBlock=oa,He.VERSION=im,He.autoMountScreens=ds,He.bridgePresent=Hr,He.connectBridge=Vl,He.createMockBridge=Lr,He.injectStyles=os,He.isScreenName=rs,He.mountScreen=fs,He.waitForApi=Br,He.whenBridgeReady=qr,Object.defineProperty(He,Symbol.toStringTag,{value:"Module"}),He})({});
