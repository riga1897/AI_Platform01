import React from 'react';
import { ShoppingBag, Search, Menu } from 'lucide-react';

interface NavbarProps {
  cartItemCount: number;
  onOpenCart: () => void;
}

export function Navbar({ cartItemCount, onOpenCart }: NavbarProps) {
  return (
    <header className="sticky top-0 z-30 bg-white border-b border-slate-200 shadow-sm">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 h-16 flex items-center justify-between">
        <div className="flex items-center gap-4">
          <button className="lg:hidden text-slate-500 hover:text-slate-900">
            <Menu size={24} />
          </button>
          <div className="font-bold text-xl tracking-tight text-slate-900 flex items-center gap-2">
            <div className="w-8 h-8 bg-blue-600 text-white rounded-lg flex items-center justify-center font-bold">AI</div>
            <span className="hidden sm:block">Retail MVP</span>
          </div>
        </div>

        <nav className="hidden lg:flex items-center gap-8 font-medium text-sm text-slate-600">
          <a href="#" className="font-semibold text-blue-600">All Products</a>
          <a href="#" className="hover:text-slate-900 transition-colors">Electronics</a>
          <a href="#" className="hover:text-slate-900 transition-colors">Home & Office</a>
          <a href="#" className="hover:text-slate-900 transition-colors">Accessories</a>
        </nav>

        <div className="flex items-center gap-4 text-slate-500">
          <button className="hover:text-slate-900 transition-colors p-2">
            <Search size={20} />
          </button>
          
          <button 
            onClick={onOpenCart}
            className="hover:text-slate-900 transition-colors p-2 relative flex items-center"
          >
            <ShoppingBag size={20} />
            {cartItemCount > 0 && (
              <span className="absolute top-1 max-w-[20px] right-0 translate-x-1/2 -translate-y-1/2 bg-blue-600 text-white text-[10px] font-bold px-1.5 py-0.5 rounded-full border-2 border-white">
                {cartItemCount}
              </span>
            )}
          </button>
        </div>
      </div>
    </header>
  );
}
