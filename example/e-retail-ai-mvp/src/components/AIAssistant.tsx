import React, { useState, useRef, useEffect } from 'react';
import { motion, AnimatePresence } from 'motion/react';
import { MessageCircle, X, Send, Bot, User } from 'lucide-react';
import { processChat } from '../lib/aiService';
import Markdown from 'react-markdown';

interface Message {
  id: string;
  role: 'user' | 'assistant';
  content: string;
}

export function AIAssistant() {
  const [isOpen, setIsOpen] = useState(false);
  const [messages, setMessages] = useState<Message[]>([
    { id: 'initial', role: 'assistant', content: "Hi there! I'm your AI Shopping Assistant. How can I help you find the perfect product today?" }
  ]);
  const [input, setInput] = useState('');
  const [isTyping, setIsTyping] = useState(false);
  const messagesEndRef = useRef<HTMLDivElement>(null);

  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  };

  useEffect(() => {
    scrollToBottom();
  }, [messages, isTyping]);

  const handleSend = async (e?: React.FormEvent) => {
    if (e) e.preventDefault();
    if (!input.trim() || isTyping) return;

    const userMsg = input.trim();
    setInput('');
    setMessages(prev => [...prev, { id: Date.now().toString(), role: 'user', content: userMsg }]);
    
    setIsTyping(true);
    const responseText = await processChat(userMsg);
    setIsTyping(false);
    
    setMessages(prev => [...prev, { id: (Date.now() + 1).toString(), role: 'assistant', content: responseText }]);
  };

  return (
    <>
      <button 
        onClick={() => setIsOpen(true)}
        className="fixed bottom-6 right-6 bg-blue-600 text-white p-4 rounded-lg shadow-sm hover:bg-blue-700 hover:shadow-md border border-slate-200/50 transition-all z-40 flex items-center justify-center pointer-events-auto"
        aria-label="Open AI Assistant"
      >
        <MessageCircle size={24} />
      </button>

      <AnimatePresence>
        {isOpen && (
          <motion.div 
            initial={{ opacity: 0, y: 20, scale: 0.95 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, y: 20, scale: 0.95 }}
            className="fixed bottom-24 right-6 w-[380px] max-w-[calc(100vw-48px)] h-[550px] max-h-[calc(100vh-120px)] bg-white rounded-xl shadow-lg border border-slate-200 z-50 flex flex-col overflow-hidden"
          >
            {/* Header */}
            <div className="bg-slate-900 text-white p-4 flex items-center justify-between">
              <div className="flex items-center gap-2">
                <div className="w-2 h-2 bg-green-400 rounded-full"></div>
                <h3 className="font-bold text-xs uppercase tracking-widest">AI Agent</h3>
              </div>
              <div className="flex items-center gap-3">
                <span className="text-[10px] opacity-60 font-mono hidden sm:inline">Active</span>
                <button 
                  onClick={() => setIsOpen(false)} 
                  className="text-slate-400 hover:text-white p-1 transition-colors"
                  aria-label="Close Assistant"
                >
                  <X size={16} />
                </button>
              </div>
            </div>

            {/* Chat Area */}
            <div className="flex-1 overflow-y-auto p-4 space-y-4 bg-white flex flex-col">
              {messages.map((msg) => (
                <div 
                  key={msg.id} 
                  className={`flex items-start gap-3 max-w-[85%] \${msg.role === 'user' ? 'self-end flex-row-reverse' : 'self-start'}`}
                >
                  {msg.role === 'assistant' ? (
                    <div className="w-8 h-8 rounded-full bg-blue-600 flex items-center justify-center text-white text-[10px] font-bold shrink-0 shadow-sm">
                      AI
                    </div>
                  ) : (
                    <div className="w-8 h-8 rounded-full bg-slate-100 flex flex-col items-center justify-center shrink-0 border border-slate-200">
                      <span className="text-xs">👤</span>
                    </div>
                  )}
                  <div className={`p-3 text-sm shadow-sm \${
                    msg.role === 'user' 
                      ? 'bg-slate-100 text-slate-900 rounded-2xl rounded-tr-none' 
                      : 'bg-blue-600 text-white rounded-2xl rounded-tl-none markdown-body prose prose-invert max-w-none prose-p:leading-relaxed prose-sm'
                  }`}>
                    {msg.role === 'assistant' ? (
                      <Markdown>{msg.content}</Markdown>
                    ) : (
                      msg.content
                    )}
                  </div>
                </div>
              ))}
              {isTyping && (
                <div className="flex items-start gap-3 self-start max-w-[85%]">
                  <div className="w-8 h-8 rounded-full bg-blue-600 flex items-center justify-center text-white text-[10px] font-bold shrink-0 shadow-sm">
                    AI
                  </div>
                  <div className="bg-blue-600 p-4 rounded-2xl rounded-tl-none shadow-sm flex items-center gap-1.5 h-10">
                    <motion.div animate={{ y: [0, -3, 0] }} transition={{ repeat: Infinity, duration: 0.6 }} className="w-1.5 h-1.5 bg-blue-200 rounded-full" />
                    <motion.div animate={{ y: [0, -3, 0] }} transition={{ repeat: Infinity, duration: 0.6, delay: 0.2 }} className="w-1.5 h-1.5 bg-blue-200 rounded-full" />
                    <motion.div animate={{ y: [0, -3, 0] }} transition={{ repeat: Infinity, duration: 0.6, delay: 0.4 }} className="w-1.5 h-1.5 bg-blue-200 rounded-full" />
                  </div>
                </div>
              )}
              <div ref={messagesEndRef} />
            </div>

            {/* Input Form */}
            <div className="p-4 border-t border-slate-200 bg-slate-50">
              <form onSubmit={handleSend} className="relative">
                <input
                  type="text"
                  value={input}
                  onChange={(e) => setInput(e.target.value)}
                  placeholder="Type a message..."
                  className="w-full bg-white border border-slate-200 text-sm rounded-full px-4 py-3 pr-12 focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-transparent transition-all shadow-sm text-slate-900 placeholder-slate-400"
                  disabled={isTyping}
                />
                <button 
                  type="submit" 
                  disabled={!input.trim() || isTyping}
                  className="absolute right-2 top-2 p-1.5 w-8 h-8 rounded-full bg-blue-600 text-white flex items-center justify-center shrink-0 disabled:bg-slate-300 hover:bg-blue-700 transition-colors shadow-sm"
                  aria-label="Send message"
                >
                  <Send size={14} className={input.trim() && !isTyping ? "translate-x-[1px]" : ""} />
                </button>
              </form>
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </>
  );
}
