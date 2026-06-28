import React, { useState, useEffect, useRef } from 'react';
import { 
  Home, 
  BookOpen, 
  Scissors, 
  FileText, 
  Settings, 
  HelpCircle,
  Bell,
  Square,
  X,
  Plus,
  Trash2,
  Check,
  Edit2,
  ArrowRight,
  Copy,
  Cpu
} from 'lucide-react';
import { motion, AnimatePresence } from 'framer-motion';
import './App.css';

interface HistoryItem {
  id: number;
  timestamp: string;
  raw: string;
  polished: string;
  duration: number;
}

interface Snippet {
  id: string;
  trigger: string;
  content: string;
}

interface Note {
  id: string;
  title: string;
  content: string;
  x: number;
  y: number;
  isOpen: boolean;
}

interface SettingsShape {
  style: string;
  outputMode: string;
  userName: string;
  mic: string;
  hotkey: string;
  dictationSounds: boolean;
  launchAtLogin: boolean;
  showFlowBar: boolean;
  showInDock: boolean;
  muteMusic: boolean;
  notifySuggestions: boolean;
  notifyAnnouncements: boolean;
  notifyMilestones: boolean;
  autoSaveNotes: boolean;
  openInNewTab: boolean;
  autoAddDictionary: boolean;
  creatorMode: boolean;
  vibeVariables: boolean;
  vibeFileTagging: boolean;
  llmMode: string;
  geminiApiKey: string;
  smartContext: boolean;
  translateMode: boolean;
  whisperModel: string;
  autoOpenBrowser: string;
}

const bannerImg = "/flow_banner_style_1776466122853.png";

interface FlowBarProps {
  status: 'idle' | 'recording' | 'processing' | 'done';
  isConnected: boolean;
  showAtAllTimes: boolean;
  onToggle: () => void;
}

const FlowBar = ({ status, isConnected, showAtAllTimes, onToggle }: FlowBarProps) => {
  if (!showAtAllTimes && status === 'idle') return null;

  return (
    <motion.div 
      drag 
      dragMomentum={false}
      className={`flow-bar ${status} ${!isConnected ? 'disconnected' : ''}`}
      initial={{ y: 20, opacity: 0 }}
      animate={{ y: 0, opacity: 1 }}
      exit={{ y: 20, opacity: 0 }}
      style={{ position: 'fixed', bottom: 40, left: '50%', transform: 'translateX(-50%)', zIndex: 99999, cursor: 'grab' }}
      onClick={(e) => {
        e.stopPropagation();
        onToggle();
      }}
    >
      <div className="flow-inner">
        <div className="flow-dot" />
        <span>
          {status === 'idle' ? 'ShoutIt' : 
           status === 'recording' ? 'Listening...' : 
           status === 'processing' ? 'Thinking...' : 'Pasted!'}
        </span>
      </div>
    </motion.div>
  );
};

interface NavItemProps {
  icon: React.ReactNode;
  label: string;
  active: boolean;
  onClick: (label: string) => void;
}

const NavItem = ({ icon, label, active, onClick }: NavItemProps) => (
  <button className={`nav-item ${active ? 'active' : ''}`} onClick={() => onClick(label)}>
    {icon} <span>{label}</span>
  </button>
);

interface StatItemProps {
  value: React.ReactNode;
  label: string;
}

const StatItem = ({ value, label }: StatItemProps) => (
  <div className="stat-item">
    <div className="stat-value">{value}</div>
    <div className="stat-label">{label}</div>
  </div>
);

const App: React.FC = () => {
  const [isConnected, setIsConnected] = useState(false);
  const [status, setStatus] = useState<'idle' | 'recording' | 'processing' | 'done'>('idle');
  const [history, setHistory] = useState<HistoryItem[]>([]);
  const [dictionary, setDictionary] = useState<Record<string, string>>({});
  const [snippets, setSnippets] = useState<Snippet[]>([]);
  const [notes, setNotes] = useState<Note[]>([]);
  const [audioDevices, setAudioDevices] = useState<string[]>([]);
  const [settings, setSettings] = useState<SettingsShape>({ 
    style: 'Professional', 
    outputMode: 'type',
    userName: 'User',
    mic: 'Default',
    hotkey: 'Alt + F8',
    dictationSounds: true,
    launchAtLogin: false,
    showFlowBar: true,
    showInDock: true,
    muteMusic: false,
    notifySuggestions: true,
    notifyAnnouncements: true,
    notifyMilestones: true,
    autoSaveNotes: true,
    openInNewTab: false,
    autoAddDictionary: false,
    creatorMode: false,
    autoOpenBrowser: 'edge_app',
    vibeVariables: false,
    vibeFileTagging: true,
    llmMode: 'local',
    geminiApiKey: '',
    smartContext: true,
    translateMode: false,
    whisperModel: 'base'
  });
  const [activeTab, setActiveTab] = useState('Home');
  const [activeSettingsTab, setActiveSettingsTab] = useState('General');
  const [historyLimit, setHistoryLimit] = useState(20);
  
  // Correction State
  const [editingId, setEditingId] = useState<number | null>(null);
  const [editingText, setEditingText] = useState('');

  // Form states
  const [newDictWrong, setNewDictWrong] = useState('');
  const [newDictRight, setNewDictRight] = useState('');
  const [newSnipTrigger, setNewSnipTrigger] = useState('');
  const [newSnipContent, setNewSnipContent] = useState('');
  const [showResetConfirm, setShowResetConfirm] = useState(false);

  const ws = useRef<WebSocket | null>(null);
  const reconnectTimeoutRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const isMountedRef = useRef(true);
  const notesRef = useRef(notes);

  useEffect(() => {
    notesRef.current = notes;
  }, [notes]);

  useEffect(() => {
    isMountedRef.current = true;

    const connect = () => {
        if (!isMountedRef.current) return;
        const socket = new WebSocket('ws://localhost:8000/ws');
        ws.current = socket;

        socket.onopen = () => {
            if (!isMountedRef.current) {
                socket.close();
                return;
            }
            setIsConnected(true);
        };

        socket.onmessage = (event) => {
            if (!isMountedRef.current) return;
            let data: Record<string, unknown>;
            try {
                data = JSON.parse(event.data);
            } catch (err) {
                console.error('Invalid WebSocket message:', event.data, err);
                return;
            }
            if (data.type === 'status') setStatus(data.value as FlowBarProps['status']);
            if (data.type === 'history') {
                console.log("History received:", data.data);
                setHistory(data.data as HistoryItem[]);
            }
            if (data.type === 'dictionary') setDictionary(data.data as Record<string, string>);
            if (data.type === 'snippets') {
                const migrated = (data.data as Snippet[]).map((s, i) => s.id ? s : { ...s, id: `legacy-${i}` });
                setSnippets(migrated);
            }
            if (data.type === 'settings') setSettings(data.data as SettingsShape);
            if (data.type === 'notes') setNotes(data.data as Note[]);
            if (data.type === 'audio_devices') {
                console.log("Audio devices received:", data.data);
                setAudioDevices(data.data as string[]);
            }
            if (data.type === 'result') {
                setStatus('done');
                setTimeout(() => setStatus('idle'), 2000);
            }
        };

        socket.onerror = (err) => {
            console.error('WebSocket error:', err);
        };

        socket.onclose = () => {
            setIsConnected(false);
            if (isMountedRef.current) {
                reconnectTimeoutRef.current = setTimeout(connect, 2000);
            }
        };
    };

    connect();

    return () => {
        isMountedRef.current = false;
        if (reconnectTimeoutRef.current) {
            clearTimeout(reconnectTimeoutRef.current);
        }
        ws.current?.close();
        ws.current = null;
    };
  }, []);

  const sendUpdate = (type: string, data: Record<string, unknown>) => {
    ws.current?.send(JSON.stringify({ type, ...data }));
  };

  const startEditing = (item: HistoryItem) => {
    setEditingId(item.id);
    setEditingText(item.polished);
  };

  const saveCorrection = (id: number) => {
    sendUpdate('correction', { id, text: editingText });
    setEditingId(null);
  };

  const countWords = (text: string) => {
    const trimmed = text.trim();
    return trimmed ? trimmed.split(/\s+/).length : 0;
  };

  const addDictTerm = () => {
    const wrong = newDictWrong.trim().toLowerCase();
    const right = newDictRight.trim();
    if (!wrong || !right) return;
    const updated = { ...dictionary, [wrong]: right };
    setDictionary(updated);
    sendUpdate('update_dict', { data: updated });
    setNewDictWrong('');
    setNewDictRight('');
  };

  const removeDictTerm = (wrong: string) => {
    const updated = { ...dictionary };
    delete updated[wrong];
    setDictionary(updated);
    sendUpdate('update_dict', { data: updated });
  };

  const clearDictionary = () => {
    if (confirm("Are you sure you want to clear the entire dictionary?")) {
        setDictionary({});
        sendUpdate('update_dict', { data: {} });
    }
  };

  const addSnippet = () => {
    const trigger = newSnipTrigger.trim();
    const content = newSnipContent.trim();
    if (!trigger || !content) return;
    const updated = [...snippets, { id: crypto.randomUUID(), trigger, content }];
    setSnippets(updated);
    sendUpdate('update_snips', { data: updated });
    setNewSnipTrigger('');
    setNewSnipContent('');
  };

  const removeSnippet = (id: string) => {
    const updated = snippets.filter(s => s.id !== id);
    setSnippets(updated);
    sendUpdate('update_snips', { data: updated });
  };

  const updateSetting = <K extends keyof SettingsShape>(key: K, value: SettingsShape[K]) => {
    const updated = { ...settings, [key]: value };
    setSettings(updated);
    sendUpdate('update_settings', { data: updated });
  };

  const updateNote = (id: string, updates: Partial<Note>) => {
    const updated = notes.map(n => n.id === id ? { ...n, ...updates } : n);
    setNotes(updated);
    sendUpdate('update_notes', { data: updated });
  };

  const createNote = () => {
    const newNote: Note = {
      id: crypto.randomUUID(),
      title: 'Untitled draft',
      content: '',
      x: 300 + (notes.length * 20),
      y: 150 + (notes.length * 20),
      isOpen: true
    };
    const updated = [...notes, newNote];
    setNotes(updated);
    sendUpdate('update_notes', { data: updated });
  };

  const deleteNote = (id: string) => {
    const updated = notes.filter(n => n.id !== id);
    setNotes(updated);
    sendUpdate('update_notes', { data: updated });
  };

  const calculateWPM = () => {
    if (history.length === 0) return 0;
    const recent = history.slice(0, 5).filter(h => (h.duration || 0) > 0);
    if (recent.length === 0) return 0;
    const totalWords = recent.reduce((acc, h) => acc + countWords(h.polished), 0);
    const totalSeconds = recent.reduce((acc, h) => acc + (h.duration || 0), 0);
    if (totalSeconds === 0) return 0;
    return Math.round((totalWords / totalSeconds) * 60);
  };

  return (
    <div className="dashboard-container">
      <aside className="sidebar">
        <div className="logo-section">
          <div className="logo-text" style={{ fontSize: '18px' }}>ShoutIt</div>
          <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
            <span style={{ fontSize: '10px', fontWeight: 700, opacity: 0.5 }}>FREE FLOW</span>
            <div className={`connection-dot ${isConnected ? 'online' : 'offline'}`} />
          </div>
        </div>

        <nav className="nav-section">
          <NavItem icon={<Home size={18} />} label="Home" active={activeTab === 'Home'} onClick={setActiveTab} />
          <NavItem icon={<BookOpen size={18} />} label="Dictionary" active={activeTab === 'Dictionary'} onClick={setActiveTab} />
          <NavItem icon={<Scissors size={18} />} label="Snippets" active={activeTab === 'Snippets'} onClick={setActiveTab} />
          <NavItem icon={<FileText size={18} />} label="Scratchpad" active={activeTab === 'Scratchpad'} onClick={setActiveTab} />
        </nav>

        <div className="sidebar-footer">
          <NavItem icon={<Settings size={16} />} label="Settings" active={activeTab === 'Settings'} onClick={setActiveTab} />
          <NavItem icon={<HelpCircle size={16} />} label="Help" active={activeTab === 'Help'} onClick={setActiveTab} />
          <div className="studio-credit">Created by Orbital Forge Studios</div>
        </div>
      </aside>

      <main className="main-content">
        <div className="app-window-controls">
          <Bell size={18} />
        </div>

        <AnimatePresence mode="wait">
          {activeTab === 'Home' && (
            <motion.div key="home" initial={{ opacity: 0, x: 10 }} animate={{ opacity: 1, x: 0 }} exit={{ opacity: 0, x: -10 }}>
              <div className="welcome-header"><h1>Welcome back,</h1></div>
              <div className="hero-stats-grid">
                <div className="banner-card">
                  <div className="banner-img-overlay" style={{ backgroundImage: `url(${bannerImg})` }} />
                  <div className="banner-content">
                    <h2>Smart Learning Engine</h2>
                    <p>Correct your dictation below to train the engine instantly.</p>
                  </div>
                </div>
                <div className="stats-card">
                  <StatItem value={(history.reduce((acc, h) => acc + countWords(h.polished), 0) / 1000).toFixed(1) + 'K'} label="total words" />
                  <StatItem value={calculateWPM()} label="wpm" />
                </div>
              </div>
              <section className="timeline-section">
                <h3>Recent Activity</h3>
                <div className="timeline-list">
                  {history.length === 0 ? <p className="empty-msg">No recent activity. Hold {settings.hotkey} to dictation.</p> : history.slice(0, historyLimit).map(h => (
                    <div key={h.id} className="timeline-entry">
                      <div className="entry-time">{new Date(h.timestamp).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}</div>
                      <div className="entry-content">
                        {editingId === h.id ? (
                            <div className="edit-box">
                                <textarea autoFocus value={editingText} onChange={e => setEditingText(e.target.value)} />
                                <button className="save-btn" onClick={() => saveCorrection(h.id)}><Check size={16} /> Save & Learn</button>
                            </div>
                        ) : (
                            <div className="display-box">
                                <div className="entry-text">{h.polished}</div>
                                <button className="edit-trigger" onClick={() => startEditing(h)} aria-label="Edit entry"><Edit2 size={12} /></button>
                            </div>
                        )}
                      </div>
                    </div>
                  ))}
                  {history.length > historyLimit && (
                    <button className="load-more-btn" onClick={() => setHistoryLimit(l => l + 20)}>Show older activity</button>
                  )}
                </div>
              </section>
            </motion.div>
          )}

          {activeTab === 'Dictionary' && (
            <motion.div key="dict" initial={{ opacity: 0, x: 10 }} animate={{ opacity: 1, x: 0 }} exit={{ opacity: 0, x: -10 }}>
              <div className="page-header">
                <h1>Dictionary</h1>
                <p>Terms Gemma 4 will prioritize for perfect spelling.</p>
              </div>
              <div className="management-card">
                <div className="dict-header-actions" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 16 }}>
                    <div className="input-row" style={{ flex: 1, marginRight: 16, marginBottom: 0, display: 'flex', gap: 8 }}>
                      <input type="text" placeholder="Wrong spelling..." value={newDictWrong} onChange={e => setNewDictWrong(e.target.value)} onKeyDown={e => e.key === 'Enter' && addDictTerm()} style={{ flex: 1 }} />
                      <input type="text" placeholder="Correct spelling..." value={newDictRight} onChange={e => setNewDictRight(e.target.value)} onKeyDown={e => e.key === 'Enter' && addDictTerm()} style={{ flex: 1 }} />
                      <button onClick={addDictTerm} aria-label="Add dictionary term"><Plus size={18} /></button>
                    </div>
                    <button onClick={clearDictionary} className="clear-btn" style={{ padding: '10px 16px', background: '#ff4b4b20', color: '#ff4b4b', border: '1px solid #ff4b4b40', borderRadius: '8px', cursor: 'pointer', fontSize: '12px', fontWeight: 600 }}>
                        Clear All
                    </button>
                </div>
                <div className="dictionary-pairs">
                  {Object.entries(dictionary).map(([wrong, right]) => (
                    <div key={wrong} className="data-item pair-card">
                      <div className="pair-info">
                        <span className="wrong-label">{wrong}</span>
                        <ArrowRight size={12} className="arrow" />
                        <span className="right-label">{right}</span>
                      </div>
                      <button onClick={() => removeDictTerm(wrong)} aria-label={`Remove ${wrong}`}><X size={12} /></button>
                    </div>
                  ))}
                  {Object.keys(dictionary).length === 0 && (
                    <p className="empty-msg">No learned terms yet. Use Correction Mode to teach the engine.</p>
                  )}
                </div>
              </div>
            </motion.div>
          )}

          {activeTab === 'Snippets' && (
            <motion.div key="snips" initial={{ opacity: 0, x: 10 }} animate={{ opacity: 1, x: 0 }} exit={{ opacity: 0, x: -10 }}>
              <div className="page-header">
                <h1>Snippets</h1>
                <p>Spoken triggers will be automatically expanded.</p>
              </div>
              <div className="management-card">
                <div className="snippet-form">
                  <input type="text" placeholder="Trigger (e.g. 'myemail')" value={newSnipTrigger} onChange={e => setNewSnipTrigger(e.target.value)} />
                  <textarea placeholder="Replacement content..." value={newSnipContent} onChange={e => setNewSnipContent(e.target.value)} />
                  <button onClick={addSnippet}>Add Snippet</button>
                </div>
                <div className="data-list">
                  {snippets.map(s => (
                    <div key={s.id} className="data-item snippet-item">
                      <div>
                        <strong>{s.trigger}</strong>
                        <p>{s.content}</p>
                      </div>
                      <button className="delete-btn" onClick={() => removeSnippet(s.id)} aria-label={`Delete snippet ${s.trigger}`} style={{ padding: '8px', cursor: 'pointer' }}>
                        <Trash2 size={16} />
                      </button>
                    </div>
                  ))}
                </div>
              </div>
            </motion.div>
          )}

          {activeTab === 'Settings' && (
            <motion.div key="style" className="settings-hub" initial={{ opacity: 0, x: 10 }} animate={{ opacity: 1, x: 0 }} exit={{ opacity: 0, x: -10 }}>
              <aside className="settings-sidebar">
                <div className="settings-category">SETTINGS</div>
                <button className={`settings-nav-item ${activeSettingsTab === 'General' ? 'active' : ''}`} onClick={() => setActiveSettingsTab('General')}><Settings size={16}/> General</button>
                <button className={`settings-nav-item ${activeSettingsTab === 'AI Model' ? 'active' : ''}`} onClick={() => setActiveSettingsTab('AI Model')}><Cpu size={16}/> AI Model</button>
                <button className={`settings-nav-item ${activeSettingsTab === 'System' ? 'active' : ''}`} onClick={() => setActiveSettingsTab('System')}><Square size={16}/> System</button>
                <button className={`settings-nav-item ${activeSettingsTab === 'Sound' ? 'active' : ''}`} onClick={() => setActiveSettingsTab('Sound')}><Bell size={16}/> Sound</button>
                <button className={`settings-nav-item ${activeSettingsTab === 'Vibe Coding' ? 'active' : ''}`} onClick={() => setActiveSettingsTab('Vibe Coding')}><strong>#</strong> Vibe coding</button>
                
                <div className="settings-category">APP SETTINGS</div>
                <button className={`settings-nav-item ${activeSettingsTab === 'Notifications' ? 'active' : ''}`} onClick={() => setActiveSettingsTab('Notifications')}><Bell size={16}/> Notifications</button>
                <button className={`settings-nav-item ${activeSettingsTab === 'Scratchpad' ? 'active' : ''}`} onClick={() => setActiveSettingsTab('Scratchpad')}><FileText size={16}/> Scratchpad</button>
                <button className={`settings-nav-item ${activeSettingsTab === 'Extras' ? 'active' : ''}`} onClick={() => setActiveSettingsTab('Extras')}><Plus size={16}/> Extras</button>
                <button className={`settings-nav-item ${activeSettingsTab === 'Account' ? 'active' : ''}`} onClick={() => setActiveSettingsTab('Account')}><Settings size={16}/> Account</button>
              </aside>

              <div className="settings-content">
                {activeSettingsTab === 'General' && (
                  <div>
                    <h1>General</h1>
                    <div className="management-card settings-entry">
                        <div className="settings-row">
                            <div>
                                <h3>Shortcuts</h3>
                                <p>Hold <strong>{settings.hotkey}</strong> and speak.</p>
                            </div>
                            <button className="secondary-btn">Change</button>
                        </div>
                        <div className="settings-row">
                            <div>
                                <h3>Microphone</h3>
                                <p>{settings.mic}</p>
                            </div>
                            <select className="settings-select" value={settings.mic} onChange={(e) => updateSetting('mic', e.target.value)}>
                                {audioDevices.map(d => <option key={d} value={d}>{d}</option>)}
                            </select>
                        </div>
                        <div className="settings-row">
                            <div>
                                <h3>Writing Style</h3>
                                <p>{settings.style}</p>
                            </div>
                            <select className="settings-select" value={settings.style} onChange={(e) => updateSetting('style', e.target.value)}>
                                <option value="Professional">Professional</option>
                                <option value="Casual">Casual</option>
                                <option value="Technical">Technical</option>
                            </select>
                        </div>
                    </div>

                    <h2 style={{ fontSize: '18px', fontWeight: 600, marginTop: '32px', marginBottom: '16px', fontFamily: "'Outfit', sans-serif" }}>Smart Features</h2>
                    <div className="management-card settings-entry">
                        <div className="settings-row">
                            <div>
                                <h3 style={{ fontSize: '14px', fontWeight: 600 }}>Smart Context-Aware Style</h3>
                                <p style={{ fontSize: '13px', color: '#666', marginTop: '2px' }}>Automatically adjusts polishing style and formatting rules based on the active application window.</p>
                            </div>
                            <input 
                              type="checkbox" 
                              checked={settings.smartContext} 
                              onChange={(e) => updateSetting('smartContext', e.target.checked)} 
                              style={{ accentColor: '#000', width: '18px', height: '18px', cursor: 'pointer' }} 
                            />
                        </div>
                        <div className="settings-row">
                            <div>
                                <h3 style={{ fontSize: '14px', fontWeight: 600 }}>Speak-to-Translate (English)</h3>
                                <p style={{ fontSize: '13px', color: '#666', marginTop: '2px' }}>Translates foreign spoken language input into English on-the-fly using local, on-device Whisper translation.</p>
                            </div>
                            <input 
                              type="checkbox" 
                              checked={settings.translateMode} 
                              onChange={(e) => updateSetting('translateMode', e.target.checked)} 
                              style={{ accentColor: '#000', width: '18px', height: '18px', cursor: 'pointer' }} 
                            />
                        </div>
                    </div>
                  </div>
                )}

                {activeSettingsTab === 'AI Model' && (
                  <div>
                    <h1>AI Model & Engine</h1>
                    <div className="management-card">
                      <div className="settings-row" style={{ flexDirection: 'column', alignItems: 'stretch', gap: 16 }}>
                        <div>
                          <h3 style={{ fontSize: '15px', fontWeight: 600 }}>Processing Mode</h3>
                          <p style={{ fontSize: '13px', color: '#666', marginTop: '2px' }}>Choose where transcription polishing is processed.</p>
                        </div>
                        <div className="settings-grid" style={{ gridTemplateColumns: '1fr 1fr', gap: 16, marginTop: 8 }}>
                          <div 
                            className={`radio-label ${settings.llmMode === 'local' ? 'active' : ''}`} 
                            onClick={() => updateSetting('llmMode', 'local')}
                            style={{ 
                              display: 'flex', 
                              flexDirection: 'column', 
                              gap: 6, 
                              padding: '16px 20px', 
                              borderRadius: '12px', 
                              border: '1px solid #eee', 
                              cursor: 'pointer', 
                              background: settings.llmMode === 'local' ? '#fafafa' : '#fff', 
                              borderColor: settings.llmMode === 'local' ? '#000' : '#eee',
                              transition: 'all 0.2s ease'
                            }}
                          >
                            <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                              <input type="radio" checked={settings.llmMode === 'local'} readOnly style={{ accentColor: '#000' }} />
                              <strong style={{ fontSize: '14px', color: '#000' }}>Local Gemma 4 (Edge)</strong>
                            </div>
                            <span style={{ fontSize: '11px', color: '#666', lineHeight: 1.4, marginTop: '4px' }}>
                              Processed completely offline on your device using Gemma 4-E4B. Free, secure, zero data leaves your PC.
                            </span>
                          </div>
                          
                          <div 
                            className={`radio-label ${settings.llmMode === 'gemini' ? 'active' : ''}`} 
                            onClick={() => updateSetting('llmMode', 'gemini')}
                            style={{ 
                              display: 'flex', 
                              flexDirection: 'column', 
                              gap: 6, 
                              padding: '16px 20px', 
                              borderRadius: '12px', 
                              border: '1px solid #eee', 
                              cursor: 'pointer', 
                              background: settings.llmMode === 'gemini' ? '#fafafa' : '#fff', 
                              borderColor: settings.llmMode === 'gemini' ? '#000' : '#eee',
                              transition: 'all 0.2s ease'
                            }}
                          >
                            <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                              <input type="radio" checked={settings.llmMode === 'gemini'} readOnly style={{ accentColor: '#000' }} />
                              <strong style={{ fontSize: '14px', color: '#000' }}>Google Gemini 3.5 Flash</strong>
                            </div>
                            <span style={{ fontSize: '11px', color: '#666', lineHeight: 1.4, marginTop: '4px' }}>
                              Processes instantly in the cloud. Blazing fast, highly intelligent, and turns off local processes to free up 5GB of RAM/VRAM!
                            </span>
                          </div>
                        </div>
                      </div>

                      {settings.llmMode === 'gemini' && (
                        <div className="settings-row" style={{ flexDirection: 'column', alignItems: 'stretch', gap: 12 }}>
                          <div>
                            <h3 style={{ fontSize: '15px', fontWeight: 600 }}>Gemini API Key</h3>
                            <p style={{ fontSize: '13px', color: '#666', marginTop: '2px' }}>To use Gemini 3.5 Flash, get a free API key from Google AI Studio.</p>
                          </div>
                          <div style={{ display: 'flex', gap: 12, alignItems: 'center', marginTop: 4 }}>
                            <input 
                              type="password" 
                              value={settings.geminiApiKey || ''} 
                              onChange={(e) => updateSetting('geminiApiKey', e.target.value)}
                              placeholder="AIzaSy..." 
                              style={{ 
                                flex: 1, 
                                padding: '10px 16px', 
                                borderRadius: '8px', 
                                border: '1px solid #eee', 
                                outline: 'none', 
                                fontFamily: 'monospace',
                                fontSize: '13px',
                                background: '#fafafa'
                              }}
                            />
                            <a 
                              href="https://aistudio.google.com/" 
                              target="_blank" 
                              rel="noreferrer"
                              className="secondary-btn"
                              style={{ 
                                display: 'inline-flex', 
                                alignItems: 'center', 
                                justifyContent: 'center', 
                                height: '38px', 
                                padding: '0 16px', 
                                borderRadius: '8px', 
                                background: '#000', 
                                border: 'none', 
                                color: '#fff', 
                                fontWeight: 600, 
                                fontSize: '12px', 
                                cursor: 'pointer', 
                                textDecoration: 'none',
                                transition: 'background 0.2s ease'
                              }}
                              onMouseOver={(e) => e.currentTarget.style.background = '#333'}
                              onMouseOut={(e) => e.currentTarget.style.background = '#000'}
                            >
                              Get Free Key
                            </a>
                          </div>
                          <span style={{ fontSize: '11px', color: '#888', marginTop: '4px' }}>
                            Your API key is stored securely on your local machine inside <code>settings.json</code>.
                          </span>
                        </div>
                      )}

                      <div className="settings-row" style={{ flexDirection: 'column', alignItems: 'stretch', gap: 12, borderTop: '1px solid #eee', paddingTop: '20px', marginTop: '20px' }}>
                        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                          <div>
                            <h3 style={{ fontSize: '15px', fontWeight: 600 }}>Local Whisper Model</h3>
                            <p style={{ fontSize: '13px', color: '#666', marginTop: '2px' }}>Choose the model size for local dictation transcription.</p>
                          </div>
                          <select 
                            className="settings-select" 
                            value={settings.whisperModel || 'base'} 
                            onChange={(e) => updateSetting('whisperModel', e.target.value)}
                            style={{ 
                              padding: '8px 12px', 
                              borderRadius: '8px', 
                              border: '1px solid #eee', 
                              fontSize: '13px', 
                              outline: 'none', 
                              background: '#fff', 
                              cursor: 'pointer' 
                            }}
                          >
                            <option value="tiny">Tiny (~39M params - Blazing Fast)</option>
                            <option value="base">Base (~74M params - Recommended)</option>
                            <option value="small">Small (~244M params - High Accuracy)</option>
                          </select>
                        </div>
                        <span style={{ fontSize: '11px', color: '#888', marginTop: '4px' }}>
                          Smaller models transcribe extremely fast (under 100ms) with minimal system load.
                        </span>
                      </div>
                    </div>
                  </div>
                )}

                {activeSettingsTab === 'System' && (
                  <div>
                    <h1>System</h1>
                    <div className="management-card">
                        <div className="settings-row">
                            <div><h3>Launch app at login</h3><p>Automatically start ShoutIt when you log in.</p></div>
                            <input type="checkbox" checked={settings.launchAtLogin} onChange={(e) => updateSetting('launchAtLogin', e.target.checked)} />
                        </div>
                        <div className="settings-row">
                            <div><h3>Show Flow bar at all times</h3><p>Keep the status bar visible even when not dictating.</p></div>
                            <input type="checkbox" checked={settings.showFlowBar} onChange={(e) => updateSetting('showFlowBar', e.target.checked)} />
                        </div>
                        <div className="settings-row">
                            <div><h3>Show app in dock</h3><p>Keep the icon in your system tray or taskbar.</p></div>
                            <input type="checkbox" checked={settings.showInDock} onChange={(e) => updateSetting('showInDock', e.target.checked)} />
                        </div>
                        <div className="settings-row">
                            <div><h3>Auto-open dashboard</h3><p>How the dashboard opens when the app starts.</p></div>
                            <select className="settings-select" value={settings.autoOpenBrowser} onChange={(e) => updateSetting('autoOpenBrowser', e.target.value)}>
                                <option value="edge_app">Microsoft Edge app mode</option>
                                <option value="default">System default browser</option>
                                <option value="none">Don't open automatically</option>
                            </select>
                        </div>
                    </div>
                  </div>
                )}

                {activeSettingsTab === 'Sound' && (
                  <div>
                    <h1>Sound</h1>
                    <div className="management-card">
                        <div className="settings-row">
                            <div><h3>Dictation and notification sounds</h3><p>Play audio cues for app actions.</p></div>
                            <input type="checkbox" checked={settings.dictationSounds} onChange={(e) => updateSetting('dictationSounds', e.target.checked)} />
                        </div>
                        <div className="settings-row">
                            <div><h3>Mute music while dictating</h3><p>Automatically lower system volume during capture.</p></div>
                            <input type="checkbox" checked={settings.muteMusic} onChange={(e) => updateSetting('muteMusic', e.target.checked)} />
                        </div>
                    </div>
                  </div>
                )}

                {activeSettingsTab === 'Notifications' && (
                  <div>
                    <h1>Notifications</h1>
                    <div className="management-card">
                        <div className="settings-row">
                            <div><h3>Suggestions</h3><p>Tips about getting set up or improving use.</p></div>
                            <input type="checkbox" checked={settings.notifySuggestions} onChange={(e) => updateSetting('notifySuggestions', e.target.checked)} />
                        </div>
                        <div className="settings-row">
                            <div><h3>Announcements</h3><p>New features or capabilities.</p></div>
                            <input type="checkbox" checked={settings.notifyAnnouncements} onChange={(e) => updateSetting('notifyAnnouncements', e.target.checked)} />
                        </div>
                        <div className="settings-row">
                            <div><h3>Milestones</h3><p>Word-count streaks and activity.</p></div>
                            <input type="checkbox" checked={settings.notifyMilestones} onChange={(e) => updateSetting('notifyMilestones', e.target.checked)} />
                        </div>
                    </div>
                  </div>
                )}

                {activeSettingsTab === 'Scratchpad' && (
                  <div>
                    <h1>Scratchpad</h1>
                    <div className="management-card">
                        <div className="settings-row">
                            <div><h3>Auto save</h3><p>Automatically save notes as you type.</p></div>
                            <input type="checkbox" checked={settings.autoSaveNotes} onChange={(e) => updateSetting('autoSaveNotes', e.target.checked)} />
                        </div>
                        <div className="settings-row">
                            <div><h3>Open in new tab</h3><p>Fresh tab when activating scratchpad.</p></div>
                            <input type="checkbox" checked={settings.openInNewTab} onChange={(e) => updateSetting('openInNewTab', e.target.checked)} />
                        </div>
                    </div>
                  </div>
                )}

                {activeSettingsTab === 'Extras' && (
                  <div>
                    <h1>Extras</h1>
                    <div className="management-card">
                        <div className="settings-row">
                            <div><h3>Auto-add to dictionary</h3><p>Adds corrected words automatically.</p></div>
                            <input type="checkbox" checked={settings.autoAddDictionary} onChange={(e) => updateSetting('autoAddDictionary', e.target.checked)} />
                        </div>
                        <div className="settings-row">
                            <div><h3>Creator mode</h3><p>Show "Dictating with Wispr Flow" overlay.</p></div>
                            <input type="checkbox" checked={settings.creatorMode} onChange={(e) => updateSetting('creatorMode', e.target.checked)} />
                        </div>
                    </div>
                  </div>
                )}

                {activeSettingsTab === 'Vibe Coding' && (
                  <div>
                    <h1>Vibe coding</h1>
                    <div className="management-card">
                       <div className="settings-row">
                            <div><h3>Variable recognition</h3><p>Better understands variables in code.</p></div>
                            <input type="checkbox" checked={settings.vibeVariables} onChange={(e) => updateSetting('vibeVariables', e.target.checked)} />
                        </div>
                        <div className="settings-row">
                            <div><h3>File Tagging in Chat</h3><p>Automatically tags files like <code>index.tsx</code></p></div>
                            <input type="checkbox" checked={settings.vibeFileTagging} onChange={(e) => updateSetting('vibeFileTagging', e.target.checked)} />
                        </div>
                    </div>
                  </div>
                )}

                {activeSettingsTab === 'Account' && (
                  <div>
                    <h1>Account</h1>
                    <div className="management-card">
                        <div className="settings-row">
                            <div><h3>User Profile</h3><p>Signed in as <strong>{settings.userName}</strong></p></div>
                            <button className="secondary-btn" onClick={() => setShowResetConfirm(true)}>Factory Reset</button>
                        </div>
                    </div>
                  </div>
                )}
              </div>
            </motion.div>
          )}

          {showResetConfirm && (
            <div className="modal-overlay" onClick={() => setShowResetConfirm(false)}>
              <div className="modal-card" onClick={e => e.stopPropagation()}>
                <h3>Factory Reset</h3>
                <p>Are you sure you want to erase all history, dictionary, snippets, and notes? This cannot be undone.</p>
                <div className="modal-actions">
                  <button className="secondary-btn" onClick={() => setShowResetConfirm(false)}>Cancel</button>
                  <button className="danger-btn" onClick={() => { sendUpdate('reset_app', {}); setShowResetConfirm(false); }}>Reset Everything</button>
                </div>
              </div>
            </div>
          )}

          {activeTab === 'Scratchpad' && (
            <motion.div key="scratchpad" initial={{ opacity: 0, x: 10 }} animate={{ opacity: 1, x: 0 }} exit={{ opacity: 0, x: -10 }}>
              <div className="section-header">
                <div>
                  <h1>Scratchpad</h1>
                  <p>Manage your drafts and long-form notes.</p>
                </div>
                <button className="add-btn" onClick={createNote} style={{ background: '#000', color: '#fff', border: 'none', padding: '10px 20px', borderRadius: '10px', fontWeight: 600, cursor: 'pointer', display: 'flex', alignItems: 'center', gap: 8 }}>
                  <Plus size={16} /> New Note
                </button>
              </div>

              <div className="notes-grid">
                {notes.map(note => (
                  <div key={note.id} className="note-card" onClick={() => updateNote(note.id, { isOpen: true })}>
                    <div className="note-card-header">
                      <div className="note-dot" />
                      <button className="note-delete" onClick={(e) => { e.stopPropagation(); deleteNote(note.id); }} aria-label="Delete note">
                        <X size={14} />
                      </button>
                    </div>
                    <h3>{note.title || 'Untitled draft'}</h3>
                    <p>{note.content.substring(0, 100) || 'Empty note...'}</p>
                  </div>
                ))}
              </div>
            </motion.div>
          )}
        </AnimatePresence>
      </main>

      <AnimatePresence>
        <FlowBar 
          status={status} 
          isConnected={isConnected} 
          showAtAllTimes={settings.showFlowBar} 
          onToggle={() => {
            if (status === 'idle') sendUpdate('start_recording', {});
            else if (status === 'recording') sendUpdate('stop_recording', {});
          }}
        />
      </AnimatePresence>

      {/* Floating Notes */}
      {notes.filter(n => n.isOpen).map(note => (
        <motion.div
          key={note.id}
          className="floating-note"
          drag
          dragMomentum={false}
          onDragEnd={(_, info) => {
            const current = notesRef.current.find(n => n.id === note.id);
            if (current) {
              updateNote(note.id, { x: current.x + info.offset.x, y: current.y + info.offset.y });
            }
          }}
          initial={{ x: note.x, y: note.y, opacity: 0, scale: 0.9 }}
          animate={{ x: note.x, y: note.y, opacity: 1, scale: 1 }}
          style={{ zIndex: 1000 }}
        >
          <div className="floating-note-header">
            <div className="floating-note-drag-handle">
              <div className="note-icon"><FileText size={14} /></div>
              <input 
                value={note.title} 
                onChange={(e) => updateNote(note.id, { title: e.target.value })}
                className="note-title-input"
                placeholder="Untitled draft"
              />
            </div>
            <div className="floating-note-controls">
              <button onClick={() => updateNote(note.id, { isOpen: false })} aria-label="Close note"><X size={16} /></button>
            </div>
          </div>
          <div className="floating-note-content">
            <textarea 
              value={note.content}
              onChange={(e) => updateNote(note.id, { content: e.target.value })}
              placeholder="Start dictating or typing..."
            />
          </div>
          <div className="floating-note-footer">
            <button className="copy-btn" onClick={() => {
              navigator.clipboard.writeText(note.content).catch(err => console.error('Copy failed:', err));
            }}>
              <Copy size={14} /> Copy
            </button>
          </div>
        </motion.div>
      ))}

    </div>
  );
};

export default App;
