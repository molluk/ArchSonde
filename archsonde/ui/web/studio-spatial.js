/* SPDX-License-Identifier: GPL-3.0-only */
/* Layered 3D positions in world coordinates. Levels are traversal depths. */
'use strict';
function spatialPositions(graph){
    const pos=new Map(), rings=new Map(), groups=new Map();
    const maxLevel=Math.max(...graph.levels.values());
    for(const id of graph.ids){
        const level=graph.levels.get(id);
        if(!groups.has(level))groups.set(level,[]);
        groups.get(level).push(id);
    }
    for(const [level,ids] of groups){
        const y=340+(level-maxLevel/2)*250;
        if(ids.length===1){pos.set(ids[0],[550,y,0]);rings.set(ids[0],0);continue;}
        let offset=0,ring=0;
        while(offset<ids.length){
            const radius=90+ring*90;
            const capacity=Math.max(3,Math.floor(2*Math.PI*radius/95));
            const count=Math.min(capacity,ids.length-offset);
            const phase=level*.36+ring*2.399963;
            for(let i=0;i<count;i++){
                const angle=phase+2*Math.PI*i/count;
                const stagger=((ring%3)-1)*34+(i%2?14:-14);
                const id=ids[offset+i];
                pos.set(id,[550+radius*Math.cos(angle),y+stagger,radius*Math.sin(angle)]);
                rings.set(id,ring+1);
            }
            offset+=count;ring++;
        }
    }
    return {pos,rings};
}
