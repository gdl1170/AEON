import React, { useState } from 'react';

interface AeonNamePickerProps {
  category: string;
  snapshotName: string;
  onConfirm: (name: string) => void;
}

const CATEGORY_LABELS: Record<string, string> = {
  'New Birth': 'una nuova nascita',
  'Learning': 'un percorso di apprendimento',
  'Expert': 'una configurazione esperta',
  'Enterprise': 'una configurazione enterprise',
};

const AeonNamePicker: React.FC<AeonNamePickerProps> = ({ category, snapshotName, onConfirm }) => {
  const [name, setName] = useState('');
  const [error, setError] = useState('');

  const handleSubmit = () => {
    const trimmed = name.trim();
    if (!trimmed) {
      setError('Inserisci un nome');
      return;
    }
    if (trimmed.length > 40) {
      setError('Massimo 40 caratteri');
      return;
    }
    onConfirm(trimmed);
  };

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'Enter') handleSubmit();
  };

  const contextLabel = CATEGORY_LABELS[category] || category;

  return (
    <div className="h-screen flex flex-col items-center justify-center bg-gradient-to-b from-gray-950 via-gray-900 to-gray-950 px-6">
      <div className="max-w-md w-full text-center">
        {/* Logo */}
        <svg width="56" height="56" viewBox="0 0 40 40" fill="none" xmlns="http://www.w3.org/2000/svg" className="mx-auto mb-6">
          <defs>
            <linearGradient id="lg-name" x1="0" y1="0" x2="1" y2="1">
              <stop offset="0%" stopColor="#c084fc" />
              <stop offset="100%" stopColor="#fb7185" />
            </linearGradient>
            <filter id="gs-name" x="-50%" y="-50%" width="200%" height="200%">
              <feGaussianBlur stdDeviation="0.5" result="b" />
              <feMerge><feMergeNode in="b" /><feMergeNode in="SourceGraphic" /></feMerge>
            </filter>
          </defs>
          <path d="M14 26 L20 10 L26 26" stroke="url(#lg-name)" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" fill="none" opacity="0.8" filter="url(#gs-name)" />
        </svg>

        <h1 className="text-xl font-bold text-white tracking-tight mb-2">
          Dai un nome al tuo AEON
        </h1>
        <p className="text-sm text-gray-400 mb-8">
          Hai scelto <span className="text-purple-400 font-semibold">{snapshotName}</span> come {contextLabel}.
          <br />
          Ora scegli un nome unico che lo rappresenti.
        </p>

        {/* Name input */}
        <div className="relative mb-4">
          <input
            type="text"
            value={name}
            onChange={(e) => { setName(e.target.value); setError(''); }}
            onKeyDown={handleKeyDown}
            placeholder="Es. Sophia, Prometheus, Epsilon..."
            maxLength={40}
            autoFocus
            className="w-full px-5 py-3.5 rounded-xl bg-gray-800/80 border border-gray-600/50 text-white text-center text-lg font-semibold placeholder-gray-600 focus:outline-none focus:border-purple-500/60 focus:ring-2 focus:ring-purple-500/20 transition-all"
          />
          <div className="absolute right-3 top-1/2 -translate-y-1/2 text-[10px] text-gray-600 font-mono">
            {name.length}/40
          </div>
        </div>

        {error && (
          <p className="text-xs text-red-400 mb-4">{error}</p>
        )}

        {/* Confirm button */}
        <button
          onClick={handleSubmit}
          className="w-full py-3 rounded-xl text-sm font-semibold bg-gradient-to-r from-purple-600 to-pink-600 hover:from-purple-500 hover:to-pink-500 text-white transition-all disabled:opacity-40"
          disabled={!name.trim()}
        >
          {name.trim() ? `Avvia ${name.trim()}` : 'Scegli un nome'}
        </button>

        <p className="text-[10px] text-gray-600 mt-4">
          Il nome apparirà nella navbar e nei file esportati. Potrai cambiarlo in seguito.
        </p>
      </div>
    </div>
  );
};

export default AeonNamePicker;
