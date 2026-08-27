import {create} from 'zustand';
import {MMKV} from 'react-native-mmkv';
import type {AppTheme} from '../theme';
import {lightTheme, darkTheme} from '../theme';
import type {TransactionRecord, HealthResponse} from '../types';

export const storage = new MMKV();

export const STORE_KEYS = {
  USER_ID: 'figment_user_id',
  THEME: 'figment_theme_dark',
  NOTIFICATIONS: 'figment_notifications',
  BIOMETRIC: 'figment_biometric',
  LOCATION_ENABLED: 'figment_location_enabled',
  TRUSTED_RECEIVERS: 'figment_trusted_receivers',
  RECEIVER_HISTORY: 'figment_receiver_history',
  WARNING_DISMISSED: 'figment_warning_dismissed',
  TRANSACTIONS: 'figment_transactions',
  SENDER_VPA: 'figment_sender_vpa',
  SENDER_NAME: 'figment_sender_name',
  BANK: 'figment_bank',
  BACKEND_URL: 'figment_backend_url',
} as const;

function generateUUID(): string {
  // Simple RFC4122 v4 compliant UUID generator
  return 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g, c => {
    const r = (Math.random() * 16) | 0;
    const v = c === 'x' ? r : (r & 0x3) | 0x8;
    return v.toString(16);
  });
}

function getUserId(): string {
  let id = storage.getString(STORE_KEYS.USER_ID);
  if (!id) {
    id = generateUUID();
    storage.set(STORE_KEYS.USER_ID, id);
  }
  return id;
}

function getReceiverHistory(): string[] {
  const raw = storage.getString(STORE_KEYS.RECEIVER_HISTORY);
  if (!raw) return [];
  try {
    return JSON.parse(raw);
  } catch {
    return [];
  }
}

function getTrustedReceivers(): string[] {
  const raw = storage.getString(STORE_KEYS.TRUSTED_RECEIVERS);
  if (!raw) return ['swiggy@icici', 'zomato@hdfcbank', 'uber@axisbank'];
  try {
    return JSON.parse(raw);
  } catch {
    return [];
  }
}

function getInitialTransactions(): TransactionRecord[] {
  const raw = storage.getString(STORE_KEYS.TRANSACTIONS);
  if (raw) {
    try {
      return JSON.parse(raw);
    } catch {
      // fallback to sample initial transactions
    }
  }

  // Prepopulate with a few realistic recent transactions for rich initial UI
  const initial: TransactionRecord[] = [
    {
      transaction_id: 'TXN_' + Date.now().toString(36).toUpperCase() + '_1',
      receiver_vpa: 'swiggy@icici',
      merchant_name: 'Swiggy Food Delivery',
      amount: 349.0,
      decision: 'ALLOW',
      risk_score: 12.4,
      timestamp: new Date(Date.now() - 3600 * 1000 * 2).toISOString(),
      reasons: [{agent: 'Pattern', reason: 'Known trusted merchant with high reputation'}],
      agent_scores: {pattern: 8, behavior: 14, network: 5, biometric: 2},
      message: 'Dinner order #49281',
      payment_source: 'manual_upi',
    },
    {
      transaction_id: 'TXN_' + Date.now().toString(36).toUpperCase() + '_2',
      receiver_vpa: 'quick.refund.helpdesk@ybl',
      merchant_name: 'Fast Refund Services',
      amount: 4999.0,
      decision: 'BLOCK',
      risk_score: 88.5,
      timestamp: new Date(Date.now() - 3600 * 1000 * 18).toISOString(),
      reasons: [
        {agent: 'Pattern', reason: 'Receiver VPA flagged in scam alert patterns (refund keyword)'},
        {agent: 'Behavior', reason: 'Unusually rapid amount modification detected'},
        {agent: 'Network', reason: 'First-time receiver with high fraud complaints'},
      ],
      agent_scores: {pattern: 92, behavior: 78, network: 95, biometric: 20},
      message: 'Electricity bill refund processing',
      payment_source: 'payment_link',
    },
    {
      transaction_id: 'TXN_' + Date.now().toString(36).toUpperCase() + '_3',
      receiver_vpa: 'unknown.peer@oksbi',
      merchant_name: 'Individual Transfer',
      amount: 1500.0,
      decision: 'CHALLENGE',
      risk_score: 54.0,
      timestamp: new Date(Date.now() - 3600 * 1000 * 48).toISOString(),
      reasons: [
        {agent: 'Behavior', reason: 'Late night payment outside usual active hours'},
        {agent: 'Pattern', reason: 'First-time individual transfer without prior history'},
      ],
      agent_scores: {pattern: 45, behavior: 62, network: 30, biometric: 10},
      message: 'Urgent rent split',
      payment_source: 'qr_scan',
    },
  ];

  storage.set(STORE_KEYS.TRANSACTIONS, JSON.stringify(initial));
  return initial;
}

export interface AppState {
  userId: string;
  userName: string;
  theme: AppTheme;
  notificationsEnabled: boolean;
  biometricEnabled: boolean;
  locationEnabled: boolean;
  senderVpa: string;
  bank: string;
  backendUrl: string;
  backendOnline: boolean;
  healthData: HealthResponse | null;
  transactions: TransactionRecord[];
  trustedReceivers: string[];
  receiverHistory: string[];

  // Actions
  setBackendUrl: (url: string) => void;
  setBackendOnline: (online: boolean) => void;
  setHealthData: (data: HealthResponse | null) => void;
  toggleTheme: () => void;
  toggleNotifications: () => void;
  toggleBiometric: () => void;
  toggleLocation: () => void;
  setSenderVpa: (vpa: string) => void;
  setUserName: (name: string) => void;
  setBank: (bank: string) => void;
  isFirstReceiver: (vpa: string) => boolean;
  addToReceiverHistory: (vpa: string) => void;
  getWarningDismissed: () => boolean;
  setWarningDismissed: (v: boolean) => void;
  addTrustedReceiver: (vpa: string) => void;
  removeTrustedReceiver: (vpa: string) => void;
  saveTransaction: (tx: TransactionRecord) => void;
  clearAllData: () => void;
}

export const useAppStore = create<AppState>((set, get) => ({
  userId: getUserId(),
  userName: storage.getString(STORE_KEYS.SENDER_NAME) ?? 'Rayyan Ahmed',
  theme: storage.getBoolean(STORE_KEYS.THEME) ? darkTheme : lightTheme,
  notificationsEnabled: storage.getBoolean(STORE_KEYS.NOTIFICATIONS) ?? true,
  biometricEnabled: storage.getBoolean(STORE_KEYS.BIOMETRIC) ?? false,
  locationEnabled: storage.getBoolean(STORE_KEYS.LOCATION_ENABLED) ?? true,
  senderVpa: storage.getString(STORE_KEYS.SENDER_VPA) ?? 'rayyan@oksbi',
  bank: storage.getString(STORE_KEYS.BANK) ?? 'State Bank of India',
  backendUrl: storage.getString(STORE_KEYS.BACKEND_URL) ?? 'http://10.0.2.2:8000',
  backendOnline: false,
  healthData: null,
  transactions: getInitialTransactions(),
  trustedReceivers: getTrustedReceivers(),
  receiverHistory: getReceiverHistory(),

  setBackendUrl: (url: string) => {
    storage.set(STORE_KEYS.BACKEND_URL, url);
    set({backendUrl: url});
  },

  setBackendOnline: (online: boolean) => set({backendOnline: online}),

  setHealthData: (data: HealthResponse | null) => set({healthData: data}),

  toggleTheme: () => {
    const isDark = !get().theme.dark;
    storage.set(STORE_KEYS.THEME, isDark);
    set({theme: isDark ? darkTheme : lightTheme});
  },

  toggleNotifications: () => {
    const next = !get().notificationsEnabled;
    storage.set(STORE_KEYS.NOTIFICATIONS, next);
    set({notificationsEnabled: next});
  },

  toggleBiometric: () => {
    const next = !get().biometricEnabled;
    storage.set(STORE_KEYS.BIOMETRIC, next);
    set({biometricEnabled: next});
  },

  toggleLocation: () => {
    const next = !get().locationEnabled;
    storage.set(STORE_KEYS.LOCATION_ENABLED, next);
    set({locationEnabled: next});
  },

  setSenderVpa: (vpa: string) => {
    storage.set(STORE_KEYS.SENDER_VPA, vpa);
    set({senderVpa: vpa});
  },

  setUserName: (name: string) => {
    storage.set(STORE_KEYS.SENDER_NAME, name);
    set({userName: name});
  },

  setBank: (bank: string) => {
    storage.set(STORE_KEYS.BANK, bank);
    set({bank});
  },

  isFirstReceiver: (vpa: string) => {
    const cleaned = vpa.trim().toLowerCase();
    // A receiver explicitly saved as trusted is a known contact even before
    // the first FIGMENT-recorded payment.  Previously this ignored the
    // trusted list and sent a contradictory `receiver_in_contacts: false`.
    return !get().receiverHistory.includes(cleaned)
      && !get().trustedReceivers.includes(cleaned);
  },

  addToReceiverHistory: (vpa: string) => {
    const cleaned = vpa.trim().toLowerCase();
    const history = get().receiverHistory.filter((h: string) => h !== cleaned);
    history.unshift(cleaned);
    const sliced = history.slice(0, 50);
    storage.set(STORE_KEYS.RECEIVER_HISTORY, JSON.stringify(sliced));
    set({receiverHistory: sliced});
  },

  getWarningDismissed: () => storage.getBoolean(STORE_KEYS.WARNING_DISMISSED) ?? false,

  setWarningDismissed: (v: boolean) => {
    storage.set(STORE_KEYS.WARNING_DISMISSED, v);
  },

  addTrustedReceiver: (vpa: string) => {
    const cleaned = vpa.trim().toLowerCase();
    const list = get().trustedReceivers.filter((r: string) => r !== cleaned);
    list.push(cleaned);
    storage.set(STORE_KEYS.TRUSTED_RECEIVERS, JSON.stringify(list));
    set({trustedReceivers: list});
  },

  removeTrustedReceiver: (vpa: string) => {
    const cleaned = vpa.trim().toLowerCase();
    const list = get().trustedReceivers.filter((r: string) => r !== cleaned);
    storage.set(STORE_KEYS.TRUSTED_RECEIVERS, JSON.stringify(list));
    set({trustedReceivers: list});
  },

  saveTransaction: (tx: TransactionRecord) => {
    const list = [tx, ...get().transactions.filter((t: TransactionRecord) => t.transaction_id !== tx.transaction_id)].slice(0, 100);
    storage.set(STORE_KEYS.TRANSACTIONS, JSON.stringify(list));
    set({transactions: list});
  },

  clearAllData: () => {
    storage.clearAll();
    const newId = generateUUID();
    storage.set(STORE_KEYS.USER_ID, newId);
    set({
      userId: newId,
      transactions: [],
      trustedReceivers: [],
      receiverHistory: [],
    });
  },
}));
