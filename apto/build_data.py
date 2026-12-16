#!/usr/bin/env python3
"""Gera apto/data.json a partir da planilha Google Sheets "Apto".
Entrada: JSON do read_range (valueRenderOption=UNFORMATTED_VALUE) das abas Gastos, Cronograma, Resumo, Imóvel
(ou 4 CSVs exportados: python3 build_data.py --csv Gastos.csv Cronograma.csv Resumo.csv Imovel.csv).
Uso: python3 build_data.py raw.json > data.json"""
import sys,json,csv,io,re,datetime
def load(argv):
  if argv[1]=='--csv': return [open(p,encoding='utf-8').read() for p in argv[2:6]]
  s=open(argv[1],encoding='utf-8').read(); s=s[s.index('{'):s.rindex('}')+1]
  d=json.loads(s); return [r['content'] for r in d['ranges']]
def rows(t): return [r for r in csv.reader(io.StringIO(t.strip('\n'))) ]
def num(x):
  if x in (None,'','-'): return 0.0
  try: return float(x)
  except: return float(re.sub(r'[^\d,.-]','',x).replace('.','').replace(',','.') or 0)
def dt(x):
  if x in (None,'','-'): return None
  try: return (datetime.date(1899,12,30)+datetime.timedelta(days=int(float(x)))).isoformat()
  except: 
    if re.match(r'\d{4}-\d\d-\d\d',x): return x[:10]
    m=re.match(r'(\d+)/(\d+)/(\d+)',x)
    if not m: return None
    d,mo,y=map(int,m.groups()); y+=2000 if y<100 else 0; return f'{y:04d}-{mo:02d}-{d:02d}'
G,C,R,I=load(sys.argv)
g=rows(G); h=[x for x in g if x and x[0]=='DATA'][0]; gi=g.index(h)
gastos=[]
for r in g[gi+1:]:
  if not any(r) or not r[1]: continue
  r+=['']*11
  gastos.append(dict(data=dt(r[0]),fornecedor=r[1],desc=r[2],qtd=r[3],total=num(r[4]),pago=num(r[5]),entrega=dt(r[7]),obs=r[8],comodo=r[9],cat=r[10]))
c=rows(C); cron=[dict(data=dt(r[0]),resp=r[1],tarefa=r[2],comodo=r[3],obs=r[4],status=r[5],tipo=r[6],fim=dt((r+['']*8)[7])) for r in c[1:] if r and r[0]]
res=rows(R); cats=[];coms=[];tot=None
for r in res[1:]:
  r+=['']*9
  if r[0].startswith('Imóvel'): r[0]='Imóvel'
  if r[5].startswith('Imóvel'): r[5]='Imóvel'
  if r[0] and r[0]!='TOTAL GERAL': coms.append(dict(nome=r[0],total=num(r[1]),pago=num(r[2]),restante=num(r[3])))
  if r[5] and r[5]!='TOTAL GERAL': cats.append(dict(nome=r[5],total=num(r[6]),pago=num(r[7]),restante=num(r[8])))
  if r[5]=='TOTAL GERAL' or r[0]=='TOTAL GERAL': tot=dict(total=num(r[6] or r[1]),pago=num(r[7] or r[2]),restante=num(r[8] or r[3]))
im=rows(I); ires={};parc=[];mode=0
for r in im:
  if not r or not r[0]: continue
  if r[0]=='ITEM': continue
  if r[0]=='Nº': mode=1; continue
  if mode==0: ires[r[0]]=r[1]
  elif r[0]!='TOTAL': parc.append(dict(n=int(float(r[0])),venc=dt(r[1]),tipo=r[2],previsto=num(r[3]),pago=num(r[4]),correcao=num(r[5]),status=r[6]))
# Pagamentos com data (a planilha não tem coluna de data de pagamento):
#  - padrão: o valor PAGO cai no mês da coluna DATA do lançamento;
#  - AJUSTES abaixo vêm das observações da planilha / aba Cronograma (editar aqui se mudar).
AJ_PAGO={'Estofare':[('2026-08-31',2/3,'Entrada (50%)'),('2026-10-30',1/3,'2ª parcela (25%)')]}
# PREV: previsões manuais que a planilha não mostra. Vazio desde 16/12/2026: Ronaldo (R$ 2.500 de 13/11)
# e CR Mármores (restante R$ 6.500) estão quitados na planilha; a CR saiu para CARTAO_FIXO abaixo.
PREV=[]
# CARTAO_FIXO (16/12/2026): linhas cujo PAGO mistura Pix e cartão sem o formato "Cartão Nx de R$ V".
#  fornecedor -> (data em que o cartão foi passado, nº de parcelas, valor no cartão); o resto do PAGO fica
#  na DATA da compra (à vista). CR Mármores: Pix R$ 2.500 em 30/10 + R$ 6.500 em 5x de R$ 1.300,
#  passado no início da obra (Cronograma: 17/11/26) -> 1ª cobrança 15/12/26 pela regra do cartão.
CARTAO_FIXO={'CR Mármores':('2026-11-17',5,6500.00)}
mov=[]
# Cartão (regra do Diego, 27/11/2026): a fatura fecha no dia 23 e é paga no dia 15.
#  - compra até o dia 23 -> 1ª (ou única) cobrança no dia 15 do mês seguinte;
#  - compra depois do dia 23 -> dia 15 de dois meses depois; demais parcelas, mês a mês.
#  Vale para "Cartão 1x" e "Cartão Nx" (pago = total) e para a parte no cartão de
#  OBS mista "Cartão Nx de R$ V" (pago != total); o resto do PAGO fica na DATA da compra.
HOJE=datetime.date.today().isoformat()
def fat(d,i):
  y,m,dd=int(d[:4]),int(d[5:7])-1+i+(1 if int(d[8:10])>23 else 0),15;y+=m//12;m=m%12
  return f'{y}-{m+1:02d}-{dd:02d}'
# "passado em dd/mm/aa" na OBS (16/12/2026): a data em que o cartão foi passado substitui a DATA da
#  compra como base da regra da fatura (Elevato passado 04/12/26 -> 15/01/27; Maharo 04/01/27 -> 15/02/27).
def passado(x):
  m=re.search(r'passado\s+em\s+(\d{1,2}/\d{1,2}/\d{2,4})',x.get('obs') or '',re.I)
  return dt(m.group(1)) if m else x['data']
def cartao(x,n,total,tag='',base=None):
  v=round(total/n,2); base=base or passado(x)
  for i in range(1,n+1):
    d=fat(base,i);val=v if i<n else round(total-v*(n-1),2)
    mov.append(dict(data=d,fornecedor=x['fornecedor'],desc=x['desc']+(f" · cartão {i}/{n}" if n>1 else ' · cartão 1x')+tag,valor=val,status='pago' if d<=HOJE else 'previsto',cat=x['cat'],cartao=1))
# PEDIDOS MISTOS (regra fixa, Diego 04/12/2026): linhas de Gastos cuja OBS começa com
# "Pedido <Loja> total R$ <X>" e descreve o pagamento são agrupadas por pedido (mesma EMPRESA +
# mesmo texto de OBS) e geram movimentos UMA vez só, sem movimentos linha a linha. Formatos:
#  - "Pago R$ V em dinheiro|Pix [dd/mm/aa]"           -> à vista, status pago (sem data: data da compra);
#  - "Cartão Nx R$ V cobrado em D dias" (V = total)    -> cobrança em compra + D dias, depois fat();
#  - "R$ V no Cartão Nx [sem juros]" (V = total)       -> N parcelas a partir de fat(compra);
#  - "Cartão Nx de R$ V" (V = valor da parcela)        -> idem, total N*V.
# Parcelas: V/N arredondado, ajuste na última. Se a OBS não puder ser lida ou dinheiro+cartão != X,
# avisa no stderr e cai no comportamento linha a linha. Pedidos antigos (sem "Pedido ... total") não mudam.
def brl(s): return round(float(s.replace('.','').replace(',','.')),2)
_V=r'R\$\s*(\d[\d.]*(?:,\d+)?)'
def parse_pedido(obs):
  m=re.match(r"\s*Pedido\s+(.+?)\s+total\s+"+_V,obs,re.I)
  if not m: return None
  rest=obs[m.end():]
  cash=[(brl(a),b) for a,_,b in re.findall(_V+r'\s+em\s+(dinheiro|pix)(?:\s+(\d{1,2}/\d{1,2}/\d{2,4}))?',rest,re.I)]
  cards=[]
  for n,de,v,days in re.findall(r'Cart[aã]o\s*(\d+)\s*x\s*(de\s+)?'+_V+r'(?:\s+cobrado\s+em\s+(\d+)\s+dias)?',rest,re.I):
    n=int(n);v=brl(v);cards.append((n,round(n*v,2) if de.strip() else v,int(days or 0)))
  for v,n in re.findall(_V+r'\s+no\s+Cart[aã]o\s*(\d+)\s*x',rest,re.I): cards.append((int(n),brl(v),0))
  tot=brl(m.group(2))
  if not (cash or cards) or abs(sum(c[0] for c in cash)+sum(c[1] for c in cards)-tot)>0.01: return None
  return dict(loja=m.group(1).strip(),total=tot,cash=cash,cards=cards)
pedidos={}
for x in gastos:
  o=x.get('obs') or ''
  if not re.match(r'\s*Pedido\s+.+?\s+total\s+R\$',o,re.I): continue
  k=(x['fornecedor'],o)
  if k not in pedidos:
    p=parse_pedido(o) if x['data'] else None
    if not p: print(f"AVISO: OBS de pedido não interpretada ou pagamento != total ({x['fornecedor']}): {o[:90]}… — mantido linha a linha",file=sys.stderr)
    else: p['linhas']=[]
    pedidos[k]=p
  if pedidos[k]: pedidos[k]['linhas'].append(x)
def pedido_misto(x): return pedidos.get((x['fornecedor'],x.get('obs') or ''))
for x in gastos:
  obs=x.get('obs') or ''
  if pedido_misto(x): continue
  if x['fornecedor'] in CARTAO_FIXO and x['data'] and x['pago']>0:
    base,n,tc=CARTAO_FIXO[x['fornecedor']]; tc=min(tc,x['pago']); cartao(x,n,tc,base=base)
    resto=round(x['pago']-tc,2)
    if resto>0: mov.append(dict(data=x['data'],fornecedor=x['fornecedor'],desc=x['desc']+' · à vista',valor=resto,status='pago',cat=x['cat']))
    continue
  mc=re.search(r'Cart[aã]o\s*(\d+)\s*x',obs,re.I)
  if mc and x['data'] and x['pago']>0 and x['fornecedor'] not in AJ_PAGO:
    n=int(mc.group(1))
    if abs(x['pago']-x['total'])<0.01:
      cartao(x,n,x['pago']); continue
    mv=re.search(r'Cart[aã]o\s*\d+\s*x\s*de\s*R\$\s*([\d.]+(?:,\d+)?)',obs,re.I)
    if mv:
      tc=min(round(n*float(mv.group(1).replace('.','').replace(',','.')),2),x['pago']); cartao(x,n,tc)
      resto=round(x['pago']-tc,2)
      if resto>0: mov.append(dict(data=x['data'],fornecedor=x['fornecedor'],desc=x['desc']+' · à vista',valor=resto,status='pago',cat=x['cat']))
      continue
  if x['pago']>0:
    for d,f,lab in AJ_PAGO.get(x['fornecedor'],[(x['data'],1,'')]):
      mov.append(dict(data=d,fornecedor=x['fornecedor'],desc=x['desc']+(' · '+lab if lab else ''),valor=round(x['pago']*f,2),status='pago',cat=x['cat']))
agg={}
for m in mov:
  if m['fornecedor'] in AJ_PAGO:
    k=(m['data'],m['fornecedor']);a=agg.setdefault(k,dict(m,desc=m['desc'].split(' · ')[-1]+' · pedido de mobília',valor=0));a['valor']=round(a['valor']+m['valor'],2)
mov=[m for m in mov if m['fornecedor'] not in AJ_PAGO]+list(agg.values())
# Pedidos mistos: movimentos uma vez por pedido (só existem se as linhas estiverem na planilha).
for (forn,_),p in pedidos.items():
  if not p: continue
  x0=p['linhas'][0]; cat=max({l['cat'] for l in p['linhas']},key=[l['cat'] for l in p['linhas']].count)
  soma=round(sum(l['pago'] for l in p['linhas']),2)
  if abs(soma-p['total'])>0.01: print(f"AVISO: pedido {p['loja']}: soma das linhas {soma} != total do pedido {p['total']}",file=sys.stderr)
  for v,d in p['cash']:
    mov.append(dict(data=dt(d) if d else x0['data'],fornecedor=forn,desc=f"Pedido {p['loja']} · dinheiro",valor=v,status='pago',cat=cat))
  par=[]
  for n,t,days in p['cards']:
    base=(datetime.date.fromisoformat(x0['data'])+datetime.timedelta(days=days)).isoformat(); v=round(t/n,2)
    par+=[(fat(base,i),v if i<n else round(t-v*(n-1),2)) for i in range(1,n+1)]
  par.sort(key=lambda a:a[0])
  for i,(d,v) in enumerate(par,1):
    mov.append(dict(data=d,fornecedor=forn,desc=f"Pedido {p['loja']} · cartão {i}/{len(par)}",valor=v,status='pago' if d<=HOJE else 'previsto',cat=cat,cartao=1))
for d,f,desc,v in PREV: mov.append(dict(data=d,fornecedor=f,desc=desc,valor=v,status='previsto',cat=''))
# Engetec: 5 boletos restantes (2/6–6/6), venc. dia 27. Total R$ 27.918,01 (última R$ 5.583,61).
# A 1/6 foi Pix em 27/11/26; as 3 linhas só entram na planilha quando os cards forem aprovados,
# com PAGO parcial (soma R$ 5.583,60). O script já não gera movimento do saldo em aberto
# (total-pago) — só do valor PAGO — então os boletos não se somam a um segundo movimento.
# Depois do lançamento, o semData do app abate esses boletos do restante Engetec (como Ronaldo
# e CR Mármores). Antes disso, cartao=1 evita que eles abatam o saldo em aberto de outros gastos.
ENGETEC=[(f'{y}-{m:02d}-27',5583.60 if i<4 else 5583.61) for i,(y,m) in enumerate([(2026,12),(2027,1),(2027,2),(2027,3),(2027,4)])]
engetec_ok=any((x.get('fornecedor') or '').lower()=='engetec' for x in gastos)
for i,(d,v) in enumerate(ENGETEC,2):
  m=dict(data=d,fornecedor='Engetec',desc=f'Engetec · boleto {i}/6',valor=v,status='pago' if d<=HOJE else 'previsto',cat='')
  if not engetec_ok: m['cartao']=1
  mov.append(m)
for p in parc:
  pago=p['status'].lower().startswith('pago')
  mov.append(dict(data=p['venc'],fornecedor='Construtora Diamond',desc=f"Parcela {p['n']}/80 · {p['tipo']}"+(' (antecipada)' if 'antecip' in p['status'].lower() else ''),
    valor=p['pago'] if (pago or p['pago']) else p['previsto'],status='pago' if pago else ('atrasada' if 'atras' in p['status'].lower() else 'previsto'),cat='Imóvel'))
json.dump(dict(geradoEm=datetime.datetime.now().astimezone().isoformat(timespec='minutes'),fonte='Google Sheets "Apto"',
  total=tot,categorias=cats,comodos=coms,gastos=gastos,cronograma=cron,imovel=dict(resumo=ires,parcelas=parc),movimentos=mov),sys.stdout,ensure_ascii=False,indent=1)
