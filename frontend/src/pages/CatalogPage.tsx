import React, { useCallback, useEffect, useState } from 'react';
import { ChevronDown, ChevronRight, Plus, Search, X } from 'lucide-react';
import { api, formatMoney } from '../api/client';
import { useAuth } from '../context/AuthContext';
import type { CategoryTreeNode, Product } from '../types';

export function CatalogPage() {
  const { employee } = useAuth();
  const canEditCatalog =
    employee?.role === 'admin' || employee?.role === 'store_manager' || employee?.role === 'stock_specialist';

  const [tree, setTree] = useState<CategoryTreeNode | null>(null);
  const [products, setProducts] = useState<Product[]>([]);
  const [selectedCat, setSelectedCat] = useState<string | null>(null);
  const [selectedSubCat, setSelectedSubCat] = useState<string | null>(null);
  const [expanded, setExpanded] = useState<Record<string, boolean>>({});
  const [search, setSearch] = useState('');

  const [showAdd, setShowAdd] = useState(false);
  const [newSku, setNewSku] = useState('');
  const [newName, setNewName] = useState('');
  const [newCat, setNewCat] = useState('Игрушки и игры');
  const [newSub, setNewSub] = useState('Конструкторы LEGO');
  const [newPrice, setNewPrice] = useState('2990');
  const [newStock, setNewStock] = useState('10');
  const [toast, setToast] = useState<{ type: 'ok' | 'err'; text: string } | null>(null);

  const showMsg = (type: 'ok' | 'err', text: string) => {
    setToast({ type, text });
    window.setTimeout(() => setToast(null), 4000);
  };

  const loadTree = useCallback(async () => {
    const t = await api.getCategoryTree();
    setTree(t);
    setExpanded((prev) => {
      if (Object.keys(prev).length > 0) return prev;
      const init: Record<string, boolean> = {};
      t.children.forEach((c) => {
        init[c.name] = true;
      });
      return init;
    });
  }, []);

  const loadProducts = useCallback(async () => {
    const list = await api.getProducts({
      category: selectedCat || undefined,
      sub_category: selectedSubCat || undefined,
      search: search.trim() || undefined,
    });
    setProducts(list);
  }, [selectedCat, selectedSubCat, search]);

  useEffect(() => {
    loadTree();
  }, [loadTree]);

  useEffect(() => {
    loadProducts();
  }, [loadProducts]);

  const handleUpdateStock = async (prod: Product, nextQty: number) => {
    if (nextQty < 0) return;
    try {
      await api.updateProductStock(prod.id, nextQty);
      await loadProducts();
      showMsg('ok', `Остаток ${prod.sku} обновлён: ${nextQty} шт.`);
    } catch (err) {
      showMsg('err', err instanceof Error ? err.message : 'Ошибка обновления остатка');
    }
  };

  const handleAddProduct = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await api.createProduct({
        sku: newSku.trim(),
        name: newName.trim(),
        category: newCat.trim(),
        sub_category: newSub.trim(),
        price: Number(newPrice),
        stock_qty: Number(newStock),
      });
      setShowAdd(false);
      setNewSku('');
      setNewName('');
      await Promise.all([loadTree(), loadProducts()]);
      showMsg('ok', 'Товар добавлен в каталог.');
    } catch (err) {
      showMsg('err', err instanceof Error ? err.message : 'Ошибка добавления товара');
    }
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-xl font-bold text-slate-900">Каталог детских товаров (Иерархический справочник)</h1>
        <div className="flex items-center gap-2.5">
          <div className="relative">
            <Search className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Поиск по SKU или названию..."
              className="pl-9 pr-3 py-2 bg-white border border-slate-200 rounded-lg text-sm w-60 focus:ring-2 focus:ring-[#0073E6]"
            />
          </div>
          {canEditCatalog && (
            <button
              type="button"
              onClick={() => setShowAdd(true)}
              className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-[#0073E6] hover:bg-[#005BB8] text-white text-sm font-semibold"
            >
              <Plus className="w-4 h-4" /> Добавить товар
            </button>
          )}
        </div>
      </div>

      {toast && (
        <div
          className={`px-4 py-3 rounded-xl text-sm font-medium border ${
            toast.type === 'ok'
              ? 'bg-emerald-50 border-emerald-200 text-emerald-800'
              : 'bg-rose-50 border-rose-200 text-rose-800'
          }`}
        >
          {toast.text}
        </div>
      )}

      {/* Split Layout matching LR8 Fig 6 */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 items-start">
        {/* Left Hierarchical Tree */}
        <div className="lg:col-span-4 bg-white border border-slate-200 rounded-xl p-5 shadow-sm">
          <h2 className="text-sm font-bold text-slate-900 mb-3.5">Иерархия каталога (ЛР5)</h2>
          {tree && (
            <div className="space-y-1 text-sm">
              <button
                type="button"
                onClick={() => {
                  setSelectedCat(null);
                  setSelectedSubCat(null);
                }}
                className={`w-full text-left px-2.5 py-2 rounded-lg font-bold flex items-center justify-between ${
                  !selectedCat ? 'bg-blue-50 text-[#0073E6]' : 'text-slate-800 hover:bg-slate-50'
                }`}
              >
                <span>▼ {tree.name}</span>
                <span className="text-xs font-semibold text-slate-400">{tree.product_count}</span>
              </button>

              <div className="pl-3 space-y-1">
                {tree.children.map((cat) => {
                  const isOpen = Boolean(expanded[cat.name]);
                  const isCatSelected = selectedCat === cat.name && !selectedSubCat;
                  return (
                    <div key={cat.name}>
                      <div className="flex items-center">
                        <button
                          type="button"
                          onClick={() => setExpanded((p) => ({ ...p, [cat.name]: !p[cat.name] }))}
                          className="p-1 text-slate-400 hover:text-slate-700"
                        >
                          {isOpen ? <ChevronDown className="w-3.5 h-3.5" /> : <ChevronRight className="w-3.5 h-3.5" />}
                        </button>
                        <button
                          type="button"
                          onClick={() => {
                            setSelectedCat(cat.name);
                            setSelectedSubCat(null);
                          }}
                          className={`flex-1 text-left px-2 py-1.5 rounded-lg font-semibold flex items-center justify-between text-xs sm:text-sm ${
                            isCatSelected ? 'bg-blue-50 text-[#0073E6]' : 'text-slate-700 hover:bg-slate-50'
                          }`}
                        >
                          <span>{cat.name}</span>
                          <span className="text-xs text-slate-400">{cat.product_count}</span>
                        </button>
                      </div>
                      {isOpen && (
                        <div className="pl-6 mt-0.5 space-y-0.5">
                          {cat.children.map((sub) => {
                            const activeSub = selectedCat === cat.name && selectedSubCat === sub.name;
                            return (
                              <button
                                key={sub.name}
                                type="button"
                                onClick={() => {
                                  setSelectedCat(cat.name);
                                  setSelectedSubCat(sub.name);
                                }}
                                className={`w-full text-left px-2.5 py-1.5 rounded-lg text-xs flex items-center justify-between ${
                                  activeSub
                                    ? 'bg-[#0073E6] text-white font-semibold'
                                    : 'text-slate-500 hover:bg-slate-50 hover:text-slate-800'
                                }`}
                              >
                                <span>• {sub.name}</span>
                                <span className={activeSub ? 'text-blue-100' : 'text-slate-400'}>
                                  {sub.product_count}
                                </span>
                              </button>
                            );
                          })}
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
            </div>
          )}
        </div>

        {/* Right Products Table */}
        <div className="lg:col-span-8 bg-white border border-slate-200 rounded-xl shadow-sm overflow-hidden">
          <div className="px-5 py-4 border-b border-slate-200 flex items-center justify-between">
            <h2 className="text-sm font-bold text-slate-900">
              Товары и актуальные остатки магазина
              {selectedCat && (
                <span className="font-normal text-slate-400 ml-2">
                  / {selectedCat}
                  {selectedSubCat ? ` → ${selectedSubCat}` : ''}
                </span>
              )}
            </h2>
            <span className="text-xs text-slate-400">Позиций: {products.length}</span>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="bg-slate-50/70 border-b border-slate-200 text-left text-xs font-semibold text-slate-500">
                  <th className="py-3 px-5">SKU</th>
                  <th className="py-3 px-4">Наименование</th>
                  <th className="py-3 px-4 text-right">Цена</th>
                  <th className="py-3 px-5 text-center">Остаток</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {products.map((p) => (
                  <tr key={p.id} className="hover:bg-slate-50/70">
                    <td className="py-3.5 px-5 font-mono text-xs text-slate-500 whitespace-nowrap">{p.sku}</td>
                    <td className="py-3.5 px-4">
                      <div className="font-medium text-slate-900">{p.name}</div>
                      <div className="text-[11px] text-slate-400">
                        {p.category} · {p.sub_category}
                      </div>
                    </td>
                    <td className="py-3.5 px-4 text-right font-bold text-slate-900 whitespace-nowrap">
                      {formatMoney(p.price)}
                    </td>
                    <td className="py-3.5 px-5 text-center whitespace-nowrap">
                      <div className="inline-flex items-center gap-1.5">
                        {canEditCatalog && (
                          <button
                            type="button"
                            onClick={() => handleUpdateStock(p, p.stock_qty - 1)}
                            disabled={p.stock_qty <= 0}
                            className="w-6 h-6 rounded border border-slate-200 text-slate-500 hover:bg-slate-100 disabled:opacity-30 text-xs font-bold"
                          >
                            −
                          </button>
                        )}
                        <span
                          className={`inline-block min-w-[64px] px-3 py-1 rounded-md text-xs font-bold ${
                            p.stock_qty === 0
                              ? 'bg-rose-100 text-rose-800'
                              : p.stock_qty <= 5
                                ? 'bg-amber-100 text-amber-800'
                                : 'bg-emerald-100 text-emerald-800'
                          }`}
                        >
                          {p.stock_qty} шт.
                        </span>
                        {canEditCatalog && (
                          <button
                            type="button"
                            onClick={() => handleUpdateStock(p, p.stock_qty + 1)}
                            className="w-6 h-6 rounded border border-slate-200 text-slate-500 hover:bg-slate-100 text-xs font-bold"
                          >
                            +
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>

      {/* Add Product Modal */}
      {showAdd && (
        <div className="fixed inset-0 z-50 bg-slate-900/50 flex items-center justify-center p-4">
          <div className="bg-white rounded-2xl shadow-xl w-full max-w-md overflow-hidden">
            <div className="px-6 py-4 border-b border-slate-200 flex items-center justify-between">
              <h3 className="text-base font-bold text-slate-900">Новый товар в каталоге</h3>
              <button type="button" onClick={() => setShowAdd(false)} className="text-slate-400 hover:text-slate-600">
                <X className="w-5 h-5" />
              </button>
            </div>
            <form onSubmit={handleAddProduct} className="p-6 space-y-3.5">
              <div>
                <label className="block text-xs font-semibold text-slate-600 mb-1">Артикул (SKU)</label>
                <input
                  required
                  value={newSku}
                  onChange={(e) => setNewSku(e.target.value)}
                  placeholder="SKU-10011"
                  className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm font-mono"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-600 mb-1">Наименование</label>
                <input
                  required
                  value={newName}
                  onChange={(e) => setNewName(e.target.value)}
                  placeholder="Конструктор LEGO Technic..."
                  className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm"
                />
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-semibold text-slate-600 mb-1">Раздел</label>
                  <input
                    required
                    value={newCat}
                    onChange={(e) => setNewCat(e.target.value)}
                    className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm"
                  />
                </div>
                <div>
                  <label className="block text-xs font-semibold text-slate-600 mb-1">Подкатегория</label>
                  <input
                    required
                    value={newSub}
                    onChange={(e) => setNewSub(e.target.value)}
                    className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm"
                  />
                </div>
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-semibold text-slate-600 mb-1">Цена, ₽</label>
                  <input
                    required
                    type="number"
                    min="1"
                    step="0.01"
                    value={newPrice}
                    onChange={(e) => setNewPrice(e.target.value)}
                    className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm"
                  />
                </div>
                <div>
                  <label className="block text-xs font-semibold text-slate-600 mb-1">Остаток, шт.</label>
                  <input
                    required
                    type="number"
                    min="0"
                    value={newStock}
                    onChange={(e) => setNewStock(e.target.value)}
                    className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm"
                  />
                </div>
              </div>
              <div className="flex justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setShowAdd(false)}
                  className="px-4 py-2 rounded-lg border border-slate-300 text-sm font-medium text-slate-700"
                >
                  Отмена
                </button>
                <button
                  type="submit"
                  className="px-4 py-2 rounded-lg bg-[#0073E6] hover:bg-[#005BB8] text-white text-sm font-semibold"
                >
                  Сохранить
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
