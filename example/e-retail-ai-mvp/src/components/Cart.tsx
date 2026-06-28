import React from 'react';
import { X, Minus, Plus, ShoppingBag } from 'lucide-react';
import { motion, AnimatePresence } from 'motion/react';
import { Product } from '../data/products';

interface CartItem extends Product {
  quantity: number;
}

interface CartProps {
  isOpen: boolean;
  onClose: () => void;
  items: CartItem[];
  onUpdateQuantity: (id: string, delta: number) => void;
  onRemoveItem: (id: string) => void;
}

export function Cart({ isOpen, onClose, items, onUpdateQuantity, onRemoveItem }: CartProps) {
  const subtotal = items.reduce((sum, item) => sum + item.price * item.quantity, 0);

  return (
    <AnimatePresence>
      {isOpen && (
        <>
          {/* Backdrop */}
          <motion.div 
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            onClick={onClose}
            className="fixed inset-0 bg-black/30 backdrop-blur-sm z-40"
          />

          {/* Cart Drawer */}
          <motion.div 
            initial={{ x: '100%' }}
            animate={{ x: 0 }}
            exit={{ x: '100%' }}
            transition={{ type: 'spring', damping: 25, stiffness: 200 }}
            className="fixed top-0 right-0 bottom-0 w-[400px] max-w-[100vw] bg-white shadow-2xl z-50 flex flex-col"
          >
            <div className="p-5 flex items-center justify-between border-b border-slate-200 bg-slate-50">
              <h2 className="text-lg font-bold text-slate-900 flex items-center gap-2">
                <ShoppingBag size={20} className="text-blue-600" />
                Your Cart
              </h2>
              <button 
                onClick={onClose}
                className="w-8 h-8 flex items-center justify-center rounded-lg hover:bg-slate-200 transition-colors text-slate-500 hover:text-slate-900"
              >
                <X size={20} />
              </button>
            </div>

            <div className="flex-1 overflow-y-auto p-4 flex flex-col gap-4 bg-slate-50/30">
              {items.length === 0 ? (
                <div className="flex-1 flex flex-col items-center justify-center text-center text-slate-500 gap-4">
                  <div className="w-16 h-16 bg-slate-100 rounded-full flex items-center justify-center border border-slate-200">
                    <ShoppingBag size={24} className="text-slate-400" />
                  </div>
                  <p>Your cart is empty.</p>
                  <button onClick={onClose} className="text-blue-600 text-sm font-semibold mt-2 hover:text-blue-700">
                    Continue Shopping
                  </button>
                </div>
              ) : (
                items.map(item => (
                  <div key={item.id} className="flex gap-4 bg-white border border-slate-200 p-3 rounded-xl shadow-sm">
                    <img src={item.image} alt={item.name} className="w-20 h-20 object-cover rounded-md bg-slate-50 border border-slate-100" />
                    <div className="flex-1 flex flex-col">
                      <div className="flex justify-between items-start">
                        <h4 className="font-semibold text-sm text-slate-900 leading-tight pr-4">{item.name}</h4>
                        <button 
                          onClick={() => onRemoveItem(item.id)}
                          className="text-slate-400 hover:text-red-500 transition-colors"
                        >
                          <X size={16} />
                        </button>
                      </div>
                      <p className="text-slate-500 font-bold uppercase tracking-wider text-[10px] mb-2">{item.category}</p>
                      
                      <div className="mt-auto flex items-center justify-between">
                        <div className="flex items-center gap-2 bg-slate-50 rounded-md p-1 border border-slate-200">
                          <button 
                            onClick={() => onUpdateQuantity(item.id, -1)}
                            className="w-6 h-6 flex items-center justify-center hover:bg-white rounded hover:shadow-sm transition-all text-slate-600"
                          >
                            <Minus size={12} />
                          </button>
                          <span className="text-xs font-semibold w-4 text-center text-slate-900">{item.quantity}</span>
                          <button 
                            onClick={() => onUpdateQuantity(item.id, 1)}
                            className="w-6 h-6 flex items-center justify-center hover:bg-white rounded hover:shadow-sm transition-all text-slate-600"
                          >
                            <Plus size={12} />
                          </button>
                        </div>
                        <span className="font-bold text-sm text-slate-900">$\${(item.price * item.quantity).toFixed(2)}</span>
                      </div>
                    </div>
                  </div>
                ))
              )}
            </div>

            {items.length > 0 && (
              <div className="p-5 bg-white border-t border-slate-200 shadow-[0_-4px_6px_-1px_rgba(0,0,0,0.05)]">
                <div className="flex justify-between text-sm text-slate-500 mb-2">
                  <span className="font-medium">Subtotal</span>
                  <span className="text-slate-900">$\${subtotal.toFixed(2)}</span>
                </div>
                <div className="flex justify-between text-sm text-slate-500 mb-4">
                  <span className="font-medium">Shipping</span>
                  <span>Calculated at checkout</span>
                </div>
                <div className="flex justify-between font-bold text-lg mb-6 text-slate-900">
                  <span>Total</span>
                  <span>$\${subtotal.toFixed(2)}</span>
                </div>
                <button className="w-full bg-blue-600 hover:bg-blue-700 text-white font-semibold py-3.5 rounded-lg shadow-sm transition-colors">
                  Proceed to Checkout
                </button>
              </div>
            )}
          </motion.div>
        </>
      )}
    </AnimatePresence>
  );
}
