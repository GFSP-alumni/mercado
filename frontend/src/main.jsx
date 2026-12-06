import React, {useEffect, useState} from 'react';
import {createRoot} from 'react-dom/client';
import {Package, ShoppingCart, LayoutDashboard, Plus, ArrowLeft, CheckCircle2, AlertTriangle} from 'lucide-react';
import './style.css';

const money = (n) => Number(n).toLocaleString('pt-BR',{style:'currency',currency:'BRL'});
async function api(path,options={}) {
 const isSales = path.startsWith('/sales');
 const baseUrl = isSales
    ? import.meta.env.VITE_SALES_API_URL
    : import.meta.env.VITE_INVENTORY_API_URL;
 const url = baseUrl
    ? `${baseUrl.replace(/\/$/, '')}${path}`
    : `/api${path}`;
 const res = await fetch(url, {
    ...options,
    headers: {
      'Content-Type': 'application/json',
      ...options.headers,
    },
  });
 const data=await res.json().catch(()=>({}));
 if(!res.ok) throw new Error(typeof data.detail==='string'?data.detail:'Não foi possível concluir a operação');
 return data;
}
function App(){
 const [page,setPage]=useState('home'),[products,setProducts]=useState([]),[error,setError]=useState(''),[notice,setNotice]=useState('');
 const [form,setForm]=useState({name:'',price:'',stock:'',min_stock:5});
 const [chosen,setChosen]=useState(''),[quantity,setQuantity]=useState(1),[cart,setCart]=useState([]),[result,setResult]=useState(null),[busy,setBusy]=useState(false);
 const load=async()=>{try{setProducts(await api('/products?limit=100'));}catch(e){setError(e.message)}};
 useEffect(()=>{load()},[]);
 const go=(p)=>{setPage(p);setError('');setNotice('')};
 const addCart=()=>{const p=products.find(x=>x.id===chosen),q=Number(quantity); if(!p||!Number.isInteger(q)||q<1){setError('Selecione um produto e informe uma quantidade válida');return} if(q>p.stock){setError(`Estoque insuficiente. Disponível: ${p.stock}`);return} if(cart.some(x=>x.id===p.id)){setError('Produto já adicionado; remova e inclua novamente');return} setCart([...cart,{...p,quantity:q}]);setError('');setChosen('');setQuantity(1)};
 const saveProduct=async(e)=>{e.preventDefault();setBusy(true);setError('');try{await api('/products',{method:'POST',body:JSON.stringify({...form,price:Number(form.price),stock:Number(form.stock),min_stock:Number(form.min_stock)})});await load();setForm({name:'',price:'',stock:'',min_stock:5});setNotice('Produto cadastrado com sucesso');go('home');setNotice('Produto cadastrado com sucesso')}catch(e){setError(e.message)}finally{setBusy(false)}};
 const sale=async()=>{if(!cart.length){setError('Adicione pelo menos um produto');return}setBusy(true);setError('');try{const data=await api('/sales',{method:'POST',body:JSON.stringify({items:cart.map(p=>({product_id:p.id,quantity:p.quantity}))})});setResult(data);setCart([]);await load();go('result')}catch(e){setError(e.message)}finally{setBusy(false)}};
 return <div className="shell"><aside><div className="brand"><Package/> Gestão Comercial</div><nav aria-label="Menu principal"><button className={page==='home'?'active':''} onClick={()=>go('home')}><LayoutDashboard/> Início / Estoque</button><button className={page==='product'?'active':''} onClick={()=>go('product')}><Plus/> Cadastrar Produto</button><button className={page==='sale'?'active':''} onClick={()=>go('sale')}><ShoppingCart/> Nova Venda</button></nav><small>MVP acadêmico · dados de demonstração</small></aside><main><header><h1>{({home:'Painel Inicial',product:'Cadastrar Produto',sale:'Nova Venda',result:'Resultado da Venda'})[page]}</h1><span>Gestão de estoque e vendas</span></header>
 {error&&<div role="alert" className="alert err"><AlertTriangle/> {error}</div>}{notice&&<div role="status" className="alert ok"><CheckCircle2/> {notice}</div>}
 {page==='home'&&<section className="panel"><div className="space"><h2>Estoque de Produtos</h2><button className="primary" onClick={()=>go('sale')}><ShoppingCart/> Nova Venda</button></div><div className="tablewrap"><table><thead><tr><th>Produto</th><th>Preço</th><th>Disponível</th></tr></thead><tbody>{products.map(p=><tr key={p.id}><td>{p.name}</td><td>{money(p.price)}</td><td>{p.stock} un.</td></tr>)}</tbody></table></div>{!products.length&&<p>Nenhum produto cadastrado. Comece em “Cadastrar Produto”.</p>}<button className="secondary" onClick={()=>go('product')}><Plus/> Cadastrar Produto</button></section>}
 {page==='product'&&<form className="panel form" onSubmit={saveProduct}><h2>Novo Produto</h2><label htmlFor="name">Nome do produto</label><input id="name" required maxLength={150} value={form.name} onChange={e=>setForm({...form,name:e.target.value})}/><label htmlFor="price">Preço (R$)</label><input id="price" required type="number" min="0" step="0.01" value={form.price} onChange={e=>setForm({...form,price:e.target.value})}/><label htmlFor="stock">Quantidade em estoque</label><input id="stock" required type="number" min="0" step="1" value={form.stock} onChange={e=>setForm({...form,stock:e.target.value})}/><label htmlFor="min">Estoque mínimo</label><input id="min" required type="number" min="0" step="1" value={form.min_stock} onChange={e=>setForm({...form,min_stock:e.target.value})}/><div className="actions"><button type="button" className="secondary" onClick={()=>go('home')}>Cancelar</button><button className="primary" disabled={busy} type="submit">Salvar Produto</button></div></form>}
 {page==='sale'&&<div className="panel"><h2>Adicionar produtos à venda</h2><p>Selecione um produto e informe a quantidade desejada.</p><div className="saleinputs"><div><label htmlFor="product">Produto</label><select id="product" value={chosen} onChange={e=>setChosen(e.target.value)}><option value="">Selecione...</option>{products.filter(p=>p.stock>0).map(p=><option key={p.id} value={p.id}>{p.name} — {money(p.price)} ({p.stock} disponíveis)</option>)}</select></div><div><label htmlFor="qty">Quantidade</label><input id="qty" type="number" min="1" step="1" value={quantity} onChange={e=>setQuantity(e.target.value)}/></div><button className="secondary" onClick={addCart}><Plus/> Adicionar Item</button></div><div className="tablewrap"><table><thead><tr><th>Produto</th><th>Qtd.</th><th>Subtotal</th><th>Ação</th></tr></thead><tbody>{cart.map(p=><tr key={p.id}><td>{p.name}</td><td>{p.quantity}</td><td>{money(p.quantity*Number(p.price))}</td><td><button className="textbtn" onClick={()=>setCart(cart.filter(x=>x.id!==p.id))}>Remover</button></td></tr>)}</tbody></table></div><div className="total">Total: {money(cart.reduce((a,p)=>a+p.quantity*Number(p.price),0))}</div><div className="actions"><button className="secondary" onClick={()=>go('home')}><ArrowLeft/> Cancelar</button><button className="primary" onClick={sale} disabled={busy||!cart.length}>Confirmar Venda</button></div></div>}
 {page==='result'&&result&&<div className="panel"><div className="success"><CheckCircle2 size={30}/><div><h2>Venda realizada com sucesso!</h2><p>Identificador: {result.id}</p></div></div><div className="tablewrap"><table><thead><tr><th>Produto</th><th>Qtd.</th><th>Subtotal</th></tr></thead><tbody>{result.items.map(x=><tr key={x.product_id}><td>{x.name}</td><td>{x.quantity}</td><td>{money(x.subtotal)}</td></tr>)}</tbody></table></div><div className="total">Total: {money(result.total)}</div><p>Estoque atualizado. Consulte as quantidades no Painel Inicial.</p><div className="actions"><button className="secondary" onClick={()=>go('home')}>Voltar ao Painel</button><button className="primary" onClick={()=>go('sale')}>Nova Venda</button></div></div>}
 </main></div>
}
createRoot(document.getElementById('root')).render(<App/>);
