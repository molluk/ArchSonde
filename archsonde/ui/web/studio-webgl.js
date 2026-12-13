/* SPDX-License-Identifier: GPL-3.0-only */
/* GPU rasterization of projected graph geometry. SVG remains the interaction layer. */
'use strict';
function createStudioWebGL(canvas, overlay, onLoss){
    let gl=null,program=null,buffer=null,loc=null,failed=false;
    let vertices=new Float32Array(16384),used=0;
    const circle=Array.from({length:25},(_,i)=>[Math.cos(i*Math.PI/12),Math.sin(i*Math.PI/12)]);
    function hide(){canvas.hidden=true;overlay.classList.remove('gpu-active');}
    function lose(){failed=true;hide();onLoss();}
    canvas.addEventListener('webglcontextlost',e=>{e.preventDefault();lose();});
    canvas.addEventListener('webglcontextrestored',()=>{gl=null;program=null;buffer=null;loc=null;failed=false;onLoss();});
    function init(){
        if(failed)return false;
        if(program)return true;
        try{
            gl=canvas.getContext('webgl',{alpha:true,antialias:true,premultipliedAlpha:true});
            if(!gl)throw Error('WebGL unavailable');
            const shader=(type,source)=>{
                const s=gl.createShader(type);gl.shaderSource(s,source);gl.compileShader(s);
                if(!gl.getShaderParameter(s,gl.COMPILE_STATUS)){gl.deleteShader(s);throw Error('Shader compilation');}return s;
            };
            const vs=shader(gl.VERTEX_SHADER,'attribute vec2 a_position; attribute vec4 a_color; varying vec4 v_color; void main(){gl_Position=vec4(a_position,0.0,1.0);v_color=a_color;}');
            const fs=shader(gl.FRAGMENT_SHADER,'precision mediump float; varying vec4 v_color; void main(){gl_FragColor=vec4(v_color.rgb*v_color.a,v_color.a);}');
            program=gl.createProgram();gl.attachShader(program,vs);gl.attachShader(program,fs);gl.linkProgram(program);gl.deleteShader(vs);gl.deleteShader(fs);
            if(!gl.getProgramParameter(program,gl.LINK_STATUS))throw Error('Shader link');
            buffer=gl.createBuffer();if(!buffer)throw Error('Buffer allocation');
            loc=[gl.getAttribLocation(program,'a_position'),gl.getAttribLocation(program,'a_color')];
            gl.enable(gl.BLEND);gl.blendFunc(gl.ONE,gl.ONE_MINUS_SRC_ALPHA);return true;
        }catch{failed=true;hide();return false;}
    }
    const colors={project:'#789bff',module:'#36b3c6',file:'#78b88b',class:'#c493f5',method:'#eead55',artifact:'#db7897',other:'#94a3b8',cluster:'#8357d9'};
    function rgba(s,a){const m=/^#([0-9a-f]{6}|[0-9a-f]{3})$/i.exec(s.trim());let h=m?m[1]:'64748b';if(h.length===3)h=[...h].map(x=>x+x).join('');return [0,2,4].map(i=>parseInt(h.slice(i,i+2),16)/255).concat(a);}
    function render(model,view,hover){
        if(!init())return false;
        try{
            if(gl.isContextLost()){hide();return false;}
            const box=overlay.getBoundingClientRect(),w=box.width,h=box.height;
            if(w<=0||h<=0){hide();return false;}
            const dpr=Math.min(2,window.devicePixelRatio||1,4096/w,4096/h), W=Math.max(1,Math.round(w*dpr)),H=Math.max(1,Math.round(h*dpr));
            if(canvas.width!==W)canvas.width=W;if(canvas.height!==H)canvas.height=H;
            const scale=Math.min(w/view[2],h/view[3]),ox=(w-view[2]*scale)/2,oy=(h-view[3]*scale)/2;
            const xy=p=>[(p[0]-view[0])*scale+ox,(p[1]-view[1])*scale+oy];
            const style=getComputedStyle(overlay),theme=(k,fallback)=>style.getPropertyValue(k).trim()||fallback;
            const accent=theme('--accent','#60a5fa'),panel=theme('--panel','#111827'),edge=theme('--edge','#64748b');
            used=0;const vert=(p,c)=>{
                if(used+6>vertices.length){const next=new Float32Array(vertices.length*2);next.set(vertices);vertices=next;}
                vertices[used++]=2*p[0]/w-1;vertices[used++]=1-2*p[1]/h;
                for(let i=0;i<4;i++)vertices[used++]=c[i];
            };
            const tri=(a,b,c,color)=>{vert(a,color);vert(b,color);vert(c,color);};
            function line(a,b,width,color){const dx=b[0]-a[0],dy=b[1]-a[1],l=Math.hypot(dx,dy);if(l<.01)return;const x=-dy/l*width/2,y=dx/l*width/2,p=[a[0]+x,a[1]+y],q=[a[0]-x,a[1]-y],r=[b[0]+x,b[1]+y],s=[b[0]-x,b[1]-y];tri(p,q,r,color);tri(q,r,s,color);}
            function disk(p,r,color){if(p[0]+r<0||p[0]-r>w||p[1]+r<0||p[1]-r>h)return;const step=r<5?2:1;for(let i=0;i<24;i+=step){const a=circle[i],b=circle[i+step];tri(p,[p[0]+r*a[0],p[1]+r*a[1]],[p[0]+r*b[0],p[1]+r*b[1]],color);}}
            function segment(e,guide=false){
                const a=xy(e.a),b=xy(e.b),dx=b[0]-a[0],dy=b[1]-a[1],l=Math.hypot(dx,dy);if(l<.1||Math.max(a[0],b[0])<-12||Math.min(a[0],b[0])>w+12||Math.max(a[1],b[1])<-12||Math.min(a[1],b[1])>h+12)return;
                const active=hover!==null&&(e.source===hover||e.target===hover),alpha=hover!==null&&!active?.14:guide?.35:.8;
                const color=rgba(e.error?'#dc2626':e.path?'#10b981':e.cycle?'#d97706':active?accent:guide?'#8357d9':edge,alpha),width=Math.max(.8,Math.min(8,(e.error||e.path||e.cycle?3.5:active?2.5:e.width||1.1)*scale));
                if(guide||e.candidate){const step=Math.max(5,7*scale, l/48),dash=step*.55;for(let t=0;t<l;t+=step){const end=Math.min(l,t+dash);line([a[0]+dx*t/l,a[1]+dy*t/l],[a[0]+dx*end/l,a[1]+dy*end/l],width,color);}}
                else line(a,b,width,color);
                if(!guide&&l>5){const u=dx/l,z=dy/l,k=Math.min(l/2,Math.max(4,6*scale));tri(b,[b[0]-u*k-z*k*.55,b[1]-z*k+u*k*.55],[b[0]-u*k+z*k*.55,b[1]-z*k-u*k*.55],color);}
            }
            const linked=new Set([hover]);for(const e of model.edges){if(e.source===hover)linked.add(e.target);if(e.target===hover)linked.add(e.source);}
            for(const e of model.guides)segment(e,true);for(const e of model.edges)segment(e);
            for(const n of model.nodes){const p=xy(n.p),r=Math.max(1,n.radius*scale),a=hover===null||linked.has(n.id)?1:.17,c=colors[n.kind]||colors.other;
                disk(p,r+Math.max(2,6*scale),rgba(c,.12*a));disk(p,r+Math.max(.8,1.5*scale),rgba(n.error|| (n.cycle?'#d97706':n.selected||n.id===hover?accent:n.open?'#b99af7':panel),a));disk(p,r,rgba(n.open||n.selected?panel:c,a));}
            gl.viewport(0,0,W,H);gl.clearColor(0,0,0,0);gl.clear(gl.COLOR_BUFFER_BIT);gl.useProgram(program);gl.bindBuffer(gl.ARRAY_BUFFER,buffer);gl.bufferData(gl.ARRAY_BUFFER,vertices.subarray(0,used),gl.DYNAMIC_DRAW);
            gl.enableVertexAttribArray(loc[0]);gl.vertexAttribPointer(loc[0],2,gl.FLOAT,false,24,0);gl.enableVertexAttribArray(loc[1]);gl.vertexAttribPointer(loc[1],4,gl.FLOAT,false,24,8);gl.drawArrays(gl.TRIANGLES,0,used/6);
            canvas.hidden=false;overlay.classList.add('gpu-active');return true;
        }catch{failed=true;hide();return false;}
    }
    return {render,hide};
}
