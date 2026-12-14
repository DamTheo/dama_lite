// This one-release adapter intentionally fails on any different upstream build.
// Import home.js directly from App.tsx once the matching upstream source is restored.
import { readFileSync as read, writeFileSync as write, mkdirSync, copyFileSync } from 'node:fs';
import { createHash } from 'node:crypto';
import { join } from 'node:path';
const [base, out] = process.argv.slice(2);
const digest = value => createHash('sha256').update(value).digest('hex');
const from = name => read(new URL(name,import.meta.url), 'utf8');
const oldJS='assets/index-CkrccDfU.js',oldCSS='assets/index-D_3kIK6q.css';
let code = read(join(base,oldJS),'utf8');
if (digest(code)!=='45bedd5120cd9d9c7500a5daa345c84d065d969290b214d304c25491594048bd')
  throw Error('Expected the signed 0.2.0-rapports.3 kiosk');
function span(start,end,withText) {
  const pos=code.indexOf(start),stop=code.indexOf(end,pos+start.length);
  if(pos===-1||pos!==code.lastIndexOf(start)||stop<0) throw Error('Unmatched anchor '+start);
  code=code.slice(0,pos)+withText+code.slice(stop);
}
span('function up(){const[s,T]', '=A.useState(null),[b,o]', from('home.js')+
  '\nconst dmlConsole=consoleComponents(A);\nfunction up(){const[s,T]');
span('return i.jsxs("main",{className:"machine-root"',',children:[i.jsxs("header"',
  'const desk=dmlConsole.useConsole(S,!!(W||K||X||it||ue||Ue||R||s?.kit_preparations?.length||s?.ui_selected_camera),E);'+
  'return i.jsxs("main",{className:"machine-root"+(desk.resting?" dml-sleep":"")+(S==="tests"?" dml-tabs "+(desk.history?"dml-history":"dml-current"):"")');
span('S==="home"&&i.jsxs("div",{className:"home-layout"',',S!=="home"&&',
  'S==="home"&&i.jsx(dmlConsole.Home,{ui:desk,Face:Cf,Camera:Ef,status:s,online:b,cameras:jl,groups:cl,open:Yl})');
span('i.jsxs("footer",{className:"machine-footer"',',ue&&S==="setup"',
  's&&!s.sharepoint_configured&&i.jsx("div",{role:"alert",className:"warning-strip",children:"SharePoint non configuré"}),'+
  'i.jsx(dmlConsole.Nav,{ui:desk,screen:S,running:il.length,pending:s?.pending_uploads||0})');
span('S==="tests"&&i.jsxs("div",{className:"tests-screen",children:[','il.length===0?',
  'S==="tests"&&i.jsxs("div",{className:"tests-screen",children:[desk.history&&!ei.length&&i.jsx("div",{className:"dml-empty",children:"Aucun historique récent"}),');
// Keep the original application callbacks intact.
const css=read(join(base,oldCSS),'utf8')+'\n'+from('home.css');
const jsName='assets/console-'+digest(code).slice(0,14)+'.js';
const cssName='assets/console-'+digest(css).slice(0,14)+'.css';
const html=read(join(base,'index.html'),'utf8').replace(oldJS,jsName).replace(oldCSS,cssName);
if(!html.includes(jsName)||!html.includes(cssName)) throw Error('Incompatible HTML');
mkdirSync(join(out,'assets'),{recursive:true});
write(join(out,jsName),code);
write(join(out,cssName),css);
copyFileSync(join(base,'damocles-logo.svg'),join(out,'damocles-logo.svg'));
write(join(out,'index.html'),html);
console.log(jsName,cssName);
