from pathlib import Path
import subprocess, html, xml.etree.ElementTree as ET
import cairosvg
ROOT=Path(__file__).resolve().parents[1]; F=ROOT/'figures'; S=ROOT/'source'; F.mkdir(exist_ok=True)
FONT='Liberation Sans'
INK='#203344'; BLUE='#eaf1f7'; GREEN='#eaf4ee'; GREY='#f3f5f6'; LINE='#4c6374'

def dot(name, body):
    path=S/(name+'.dot'); path.write_text('digraph G {\n graph [bgcolor="white", pad="0.18", nodesep="0.35", ranksep="0.40", fontname="Liberation Sans", fontsize=14];\n node [shape=box, style="rounded,filled", fillcolor="#f4f7f9", color="#4c6374", fontcolor="#203344", fontname="Liberation Sans", fontsize=12, margin="0.12,0.09"];\n edge [color="#4c6374", fontcolor="#203344", fontname="Liberation Sans", fontsize=11, arrowsize=0.7];\n'+body+'\n}',encoding='utf-8')
    subprocess.run(['dot','-Tsvg',str(path),'-o',str(F/(name+'.svg'))],check=True)
    subprocess.run(['dot','-Tpng','-Gdpi=220',str(path),'-o',str(F/(name+'.png'))],check=True)

dot('01_system_structure',r'''
rankdir=TB;
{rank=same; a [label="Потік A\nλA = 0,20 хв⁻¹"]; b [label="Потік B\nλB = 0,07 хв⁻¹"]; c [label="Потік C\nλC = 0,06 хв⁻¹"];}
subgraph cluster_sys { label="Інформаційна система"; labeljust=l; color="#8da1b2"; style=rounded;
{rank=same; qa [label="Черга A (FIFO)"]; qb [label="Черга B (FIFO)"]; qc [label="Черга C (FIFO)"];}
d [label="Диспетчер\nСтратегія S1–S5; вибір серед допустимих завдань",fillcolor="#eaf1f7"];
p [label="Обробка завдань\nA: 1 од.; B: 1 од.; C: усі M од.",fillcolor="#eaf4ee"];
m [label="Спільний ресурс пам’яті\nM = 2 (базова модель)",shape=box];
qa->d; qb->d; qc->d; d->p [label="дозвіл на запуск"]; {rank=same;p;m;} m->p [dir=both,label="виділення / повернення"];
}
a->qa; b->qb; c->qc;
out [label="Виконані завдання A, B, C",shape=oval]; p->out;
''')
dot('03_dispatcher',r'''
rankdir=TB;
start [shape=oval,label="Надходження або завершення\nобробки завдання"];
state [label="Оновити черги та вільну пам’ять"];
enabled [label="Є допустимий клас?\nQᵢ > 0 і Mвіл ≥ wᵢ",shape=diamond,fillcolor="#eaf1f7"];
priority [label="Визначити максимальний пріоритет\nсеред допустимих класів"];
tie [shape=diamond,label="Кілька класів\nз цим пріоритетом?",fillcolor="#eaf1f7"];
rand [label="Вибрати один клас\nрівноймовірно"];
first [label="Вибрати єдиний клас"];
reserve [label="Взяти перше завдання класу (FIFO);\nвиділити wᵢ одиниць пам’яті;\nрозпочати обробку",fillcolor="#eaf4ee"];
end [shape=oval,label="Очікувати наступної події"];
start->state->enabled; enabled->priority [label="так"]; enabled->end [label="ні"]; priority->tie; tie->rand [label="так"]; tie->first [label="ні"]; {rank=same;rand;first;} rand->reserve;first->reserve;reserve->enabled [constraint=false,label="повторити"];
''')
dot('05_simulation_algorithm',r'''
rankdir=TB;
start [shape=oval,label="Початок Run(H)"];
init [label="t = 0; Transform()\nПочаткові маркірування задано\nпід час створення моделі"];
cond [shape=diamond,label="t < H?",fillcolor="#eaf1f7"];
next [label="tₙ = min NextTime(obj)\nb = min(tₙ, H)"];
stat [label="OnInterval(t, b)\nНакопичити інтеграли статистики\nз урахуванням Tпп"];
advance [label="t = b"];
check [shape=diamond,label="tₙ > H?",fillcolor="#eaf1f7"];
transform [label="Transform()\nEout → Ein → перевірка стану",fillcolor="#eaf4ee"];
finish [shape=oval,label="Завершення Run(H)\nОбчислення Statistics.Result()"];
start->init->cond; cond->next [label="так"]; cond->finish [label="ні"]; next->stat->advance->check; check->finish [label="так"]; check->transform [label="ні"]; transform->cond [constraint=false];
''')
dot('06_state_transformation',r'''
rankdir=TB;
start [shape=oval,label="Transform(t)"];
budget [label="Встановити ліміт запусків\nу поточний момент часу"];
out [label="Eout: випадковий порядок об’єктів\nз NextTime = t; завершити всі\nналежні переходи в момент t",fillcolor="#eaf1f7"];
en [shape=diamond,label="Існує об’єкт\nз дозволеним переходом?"];
pass [label="Випадковий порядок об’єктів;\nдля кожного дозволеного — Input(t)"];
local [label="Ein: доки є дозволені переходи,\nвибирати максимальний пріоритет,\nза рівності — випадковий перехід;\nEnter(t), зменшити ліміт",fillcolor="#eaf4ee"];
limit [shape=diamond,label="Ліміт вичерпано?"];
error [shape=oval,label="Виняток: можливий\nцикл нульового часу",fillcolor="#f8eeee"];
zero [shape=diamond,label="Існує NextTime = t?"];
inv [label="OnStableState(t)\nПеревірка інваріантів; запис за потреби"];
end [shape=oval,label="Повернення до Run"];
start->budget->out->en; en->pass [label="так"];pass->local;local:w->en:w [constraint=false,label="наступний прохід"];local->error [style=dashed,label="перевищено ліміт\nу Input"];
en->limit [label="ні"];limit->error [label="так"];limit->zero [label="ні"];zero:e->out:e [constraint=false,label="так: нульова затримка"];zero->inv [label="ні"];inv->end;
''')
# UML: records and actual references, not invented inheritance.
dot('07_uml_core',r'''
node [shape=record,style=filled,fillcolor="white",fontsize=11]; rankdir=TB;
model [label="{PetriObjectModel|− objects : PetriObject[]\l− random : Random\l+ Time : double\l|+ Run(horizon)\l− Transform()\l+ OnInterval\l+ OnStableState\l}",fillcolor="#eaf1f7"];
obj [label="{PetriObject|+ Net : PetriNet\l+ Enabled : bool\l+ NextTime : double\l|~ Output(time, random)\l~ Input(time, random, budget) : int\l}"];
net [label="{PetriNet|+ Name : string\l+ Places : IReadOnlyList\l+ Transitions : IReadOnlyList\l}"];
trans [label="{PetriTransition|+ Name : string\l+ Priority : int\l+ Inputs, Outputs : IReadOnlyList\l+ Active : int\l+ NextTime : double\l+ Enabled : bool\l+ Started, Completed : long\l− buffer : PriorityQueue\l|~ Enter(time)\l~ Exit(time)\l+ OnStart, OnFinish\l}"];
place [label="{PetriPlace|+ Name : string\l+ Marking : int\l|~ Change(delta)\l}"];
arc [label="{«record» Arc|+ Place : PetriPlace\l+ Weight : int\l}"];
firing [label="{«record struct» Firing|+ Id : long\l+ Start : double\l+ End : double\l}"];
model->obj [dir=both,arrowtail=odiamond,arrowhead=none,headlabel="1..*"];
obj->net [arrowhead=none,headlabel="1"];
net->trans [dir=both,arrowtail=odiamond,arrowhead=none,headlabel="0..*"];
net->place [dir=both,arrowtail=odiamond,arrowhead=none,headlabel="0..*",label="спільні позиції"];
trans->arc [dir=both,arrowtail=diamond,arrowhead=none,headlabel="0..*"];
arc->place [headlabel="1",arrowhead=vee];
trans->firing [dir=both,arrowtail=diamond,arrowhead=none,headlabel="0..*"];
{rank=same;trans;place;} {rank=same;arc;firing;}
''')
dot('08_uml_application',r'''
node [shape=record,style=filled,fillcolor="white",fontsize=11];rankdir=TB;
p [label="{«record» SimulationParameters|+ Horizon, Warmup, Scale : double\l+ Capacity, Seed : int\l+ Strategy : PriorityStrategy\l+ ArrivalRates, ServiceRates : double[]\l+ Priorities : int[]\l}"];
s [label="{«enum» PriorityStrategy|S1, S2, S3, S4, S5}"];
b [label="{B14Model|+ Parameters : SimulationParameters\l+ Queues, Done : PetriPlace[]\l+ Memory : PetriPlace\l+ Arrivals, Services : PetriTransition[]\l+ Engine : PetriObjectModel\l+ Statistics : StatisticsCollector\l|+ Run() : SimulationResult\l+ VerifyInvariants()\l}",fillcolor="#eaf1f7"];
engine [label="{PetriObjectModel|+ Run(horizon)\l+ OnInterval, OnStableState\l}"];
collector [label="{StatisticsCollector|− waiting : Queue[]\l− inService : Dictionary[]\l− queueArea, busyArea : double[]\l− waitSum, residenceSum : double[]\l|− Observe(from, to)\l+ Result() : SimulationResult\l}"];
trace [label="{EventTrace|− model : B14Model\l− writer : TextWriter\l− sequence : long\l|− Write(time, phase, obj, t, f)\l}"];
result [label="{«record» SimulationResult|+ Horizon, Warmup, Scale : double\l+ Seed, Capacity : int\l+ Strategy : PriorityStrategy\l+ Utilization, MeanQueue : double\l+ MeanWait, MeanResidence : double?\l+ Classes : IReadOnlyList\l}"];
cls [label="{«record» ClassResult|+ Class : string\l+ Arrivals, Completed : long\l+ WaitingAtEnd, BusyAtEnd : int\l+ MeanQueue, MeanBusy : double\l+ WaitSamples, ResidenceSamples : long\l+ MeanWait, MeanResidence, MeanService : double?\l}"];
rng [label="{«static» RandomDelay|+ Exponential(rate, seed) : Func\l}"];
b->rng [style=dashed,arrowhead=vee,label="використовує"];p->s [style=dashed,arrowhead=vee];b->p [arrowhead=vee];b->engine [dir=both,arrowtail=diamond,arrowhead=none];b->collector [dir=both,arrowtail=diamond,arrowhead=none];collector->b [arrowhead=vee,constraint=false];trace->b [arrowhead=vee];collector->result [style=dashed,arrowhead=vee,label="створює"];result->cls [dir=both,arrowtail=odiamond,arrowhead=none,headlabel="3"];
{rank=same;engine;collector;}
''')
# SVG helper, editable vector sources; use exact geometry for BPMN DI.
class SVG:
    def __init__(self,w,h): self.w=w;self.h=h;self.a=[f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}"><defs><marker id="arrow" markerWidth="8" markerHeight="8" refX="7" refY="4" orient="auto" markerUnits="userSpaceOnUse"><path d="M0 0 L8 4 L0 8 Z" fill="{LINE}"/></marker><marker id="open" markerWidth="10" markerHeight="10" refX="9" refY="5" orient="auto" markerUnits="userSpaceOnUse"><path d="M0 0 L9 5 L0 10" fill="none" stroke="{LINE}" stroke-width="1.4"/></marker></defs><rect width="100%" height="100%" fill="white"/>']
    def rect(self,x,y,w,h,fill='white',rx=0,dash=False):self.a.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" fill="{fill}" stroke="{LINE}" stroke-width="1.6"'+(' stroke-dasharray="7 5"' if dash else '')+'/>')
    def text(self,x,y,t,size=18,weight='normal',anchor='middle'):
        for i,l in enumerate(t.split('\n')): self.a.append(f'<text x="{x}" y="{y+i*(size+4)}" font-family="Liberation Sans, sans-serif" font-size="{size}" font-weight="{weight}" fill="{INK}" text-anchor="{anchor}">{html.escape(l)}</text>')
    def path(self,d,arrow=True,dash=False,openarrow=False):self.a.append(f'<path d="{d}" fill="none" stroke="{LINE}" stroke-width="1.7"'+(' stroke-dasharray="6 5"' if dash else '')+(f' marker-end="url(#{"open" if openarrow else "arrow"})"' if arrow else '')+'/>')
    def circle(self,x,y,r,fill='white',sw=1.7):self.a.append(f'<circle cx="{x}" cy="{y}" r="{r}" fill="{fill}" stroke="{LINE}" stroke-width="{sw}"/>')
    def save(self,name):
        p=S/(name+'.svg');p.write_text(''.join(self.a)+'</svg>',encoding='utf-8'); (F/(name+'.svg')).write_bytes(p.read_bytes());cairosvg.svg2png(url=str(p),write_to=str(F/(name+'.png')),scale=2.6)

# BPMN collaboration: one process instance per job; dispatcher is a black-box pool.
v=SVG(800,770)
v.rect(20,20,475,730);v.rect(20,20,475,44,BLUE);v.text(257,48,'Обробка одного завдання',20,'bold')
v.rect(555,20,225,730,GREY);v.text(667,50,'Диспетчер',20,'bold');v.text(667,100,'Вибір класу серед\nдопустимих; FIFO\nв межах класу',17);v.text(667,188,'Атомарне виділення\nресурсу перед\nнаданням дозволу',17);v.text(667,632,'Повернення ресурсу\nпісля завершення',17)
shapes={'start':(237,85,40,40),'register':(107,159,300,72),'permit':(107,278,300,72),'service':(107,397,300,72),'release':(107,516,300,72),'end':(237,650,40,40)}
v.circle(257,105,20);v.text(285,110,'Надходження A, B або C',15,anchor='start')
for id,label,fill in [('register','Зареєструвати завдання\nу черзі його класу',BLUE),('permit','Очікувати дозволу\nна початок обробки',BLUE),('service','Виконати завдання\n(експоненційний час)',GREEN),('release','Повідомити про завершення\nта звільнення ресурсу',BLUE)]:
    x,y,w,h=shapes[id];v.rect(x,y,w,h,fill,12);v.text(x+w/2,y+29,label,18)
    if id!='service':
        v.rect(x+10,y+9,18,12,'white' if id=='permit' else INK);v.a.append(f'<path d="M{x+10} {y+9} l9 7 l9 -7" fill="none" stroke="{LINE if id=="permit" else "white"}" stroke-width="1.2"/>')
v.circle(257,670,20,sw=3.5);v.text(257,712,'Завдання виконано',16)
seq=[('start','register'),('register','permit'),('permit','service'),('service','release'),('release','end')]
for a,b in seq:
    x,y,w,h=shapes[a];x2,y2,w2,h2=shapes[b];v.path(f'M{x+w/2} {y+h} L{x2+w2/2} {y2}')
for y,reverse in [(195,False),(314,True),(552,False)]:
    x1,x2=(555,407) if reverse else (407,555);v.circle(x1,y,3.5);v.path(f'M{x1} {y} L{x2} {y}',True,True,True)
v.text(481,183,'реєстрація',13);v.text(481,302,'дозвіл',13);v.text(481,540,'завершення',13)
v.save('02_bpmn')
# Native BPMN 2.0 XML with DI, conceptual, non-executable.
ns={'bpmn':'http://www.omg.org/spec/BPMN/20100524/MODEL','bpmndi':'http://www.omg.org/spec/BPMN/20100524/DI','dc':'http://www.omg.org/spec/DD/20100524/DC','di':'http://www.omg.org/spec/DD/20100524/DI'}
for k,u in ns.items():ET.register_namespace(k,u)
def el(parent,tag,**attrs):
    prefix,name=tag.split(':');return ET.SubElement(parent,'{'+ns[prefix]+'}'+name,{k:str(x) for k,x in attrs.items()})
r=ET.Element('{'+ns['bpmn']+'}definitions',{'id':'B14Definitions','targetNamespace':'urn:b14:conceptual'})
for id,name in [('msg_register','Реєстрація'),('msg_permit','Дозвіл'),('msg_release','Завершення')]:el(r,'bpmn:message',id=id,name=name)
p=el(r,'bpmn:process',id='job',isExecutable='false');
for id,tag,name,msg in [('start','startEvent','Надходження A, B або C',None),('register','sendTask','Зареєструвати завдання у черзі його класу','msg_register'),('permit','receiveTask','Очікувати дозволу на початок обробки','msg_permit'),('service','task','Виконати завдання (експоненційний час)',None),('release','sendTask','Повідомити про завершення та звільнення ресурсу','msg_release'),('end','endEvent','Завдання виконано',None)]:
    n=el(p,'bpmn:'+tag,id=id,name=name,**({'messageRef':msg} if msg else {}))
    for i,(a,b) in enumerate(seq):
        if b==id:el(n,'bpmn:incoming').text=f'f{i}'
        if a==id:el(n,'bpmn:outgoing').text=f'f{i}'
for i,(a,b) in enumerate(seq):el(p,'bpmn:sequenceFlow',id=f'f{i}',sourceRef=a,targetRef=b)
c=el(r,'bpmn:collaboration',id='collab');el(c,'bpmn:participant',id='pool_job',name='Обробка одного завдання',processRef='job');el(c,'bpmn:participant',id='pool_dispatch',name='Диспетчер')
messages=[('register','pool_dispatch','msg_register',195,False),('pool_dispatch','permit','msg_permit',314,True),('release','pool_dispatch','msg_release',552,False)]
for i,(a,b,msg,y,rev) in enumerate(messages):el(c,'bpmn:messageFlow',id=f'm{i}',sourceRef=a,targetRef=b,messageRef=msg)
d=el(r,'bpmndi:BPMNDiagram',id='diagram');plane=el(d,'bpmndi:BPMNPlane',id='plane',bpmnElement='collab')
for id,coords in {'pool_job':(20,20,475,730),'pool_dispatch':(555,20,225,730),**shapes}.items():
    sh=el(plane,'bpmndi:BPMNShape',id='di_'+id,bpmnElement=id,**({'isHorizontal':'false'} if id.startswith('pool') else {}));el(sh,'dc:Bounds',**dict(zip(['x','y','width','height'],coords)))
for i,(a,b) in enumerate(seq):
    ed=el(plane,'bpmndi:BPMNEdge',id='di_f'+str(i),bpmnElement='f'+str(i));x,y,w,h=shapes[a];x2,y2,w2,h2=shapes[b];el(ed,'di:waypoint',x=x+w/2,y=y+h);el(ed,'di:waypoint',x=x2+w2/2,y=y2)
for i,(a,b,msg,y,rev) in enumerate(messages):
    ed=el(plane,'bpmndi:BPMNEdge',id='di_m'+str(i),bpmnElement='m'+str(i));x1,x2=(555,407) if rev else (407,555);el(ed,'di:waypoint',x=x1,y=y);el(ed,'di:waypoint',x=x2,y=y)
ET.indent(r);ET.ElementTree(r).write(S/'02_bpmn.bpmn',encoding='utf-8',xml_declaration=True)
# Petri-object model, shared places drawn once, as in C# and PNML.
v=SVG(1010,680)
v.rect(365,25,625,615,'#f7fafc',12,True);v.text(677,54,'O₄ — Система обробки',21,'bold')
for i,(k,y,mean,sm,pr) in enumerate(zip('ABC',[135,325,515],['5','14,286','16,667'],['4','5','10'],[3,2,1])):
    v.rect(20,y-85,320,155,'#f7fafc',12,True);v.text(180,y-58,f'O{i+1} — Генератор {k}',19,'bold')
    v.circle(80,y,20);v.circle(80,y,5,INK);v.text(80,y+43,f'G{k}',17)
    v.rect(215,y-25,14,50,INK);v.text(222,y+45,f'Tg{k}: Exp({mean})',16)
    v.path(f'M100 {y} L215 {y}');v.path(f'M222 {y-25} C222 {y-45} 80 {y-45} 80 {y-20}')
    v.circle(435,y,20);v.text(435,y-32,f'Q{k}',18,'bold');v.path(f'M229 {y} L415 {y}');v.path(f'M455 {y} L610 {y}')
    v.rect(610,y-25,14,50,INK);v.text(617,y-42,f'T{k}: Exp({sm}); p={pr}',17)
    v.circle(617,y+95,20);v.path(f'M617 {y+25} L617 {y+75}');v.text(650,y+100,f'D{k}',18,'bold','start')
# Memory center; two arcs per service, weights at endpoints.
v.circle(890,325,29);v.circle(882,325,5,INK);v.circle(898,325,5,INK);v.text(890,432,'Pм: вільна пам’ять',17,'bold');v.text(890,455,'M₀ = 2',16)
for y,w,xi,yi,xo,yo in [(135,1,876,300,868,306),(325,1,862,318,862,332),(515,2,868,344,876,350)]:
    # distinct endpoints on the boundary of the shared memory place
    v.path(f'M{xi} {yi} C800 {yi} 750 {y-13} 624 {y-13}')
    v.path(f'M624 {y+13} C750 {y+13} 800 {yo} {xo} {yo}')
    v.text(664,y-20,str(w),16);v.text(664,y+32,str(w),16)
v.text(505,662,'Exp(m) — експоненційний розподіл із середнім m, хв; p — пріоритет S1; неявна кратність дуги = 1.',15)
v.save('04_petri_objects')
