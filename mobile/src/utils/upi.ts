import type {ParsedUpiData, PaymentSource} from '../types';
import {parseRazorpayLink} from '../services/razorpay';

/**
 * Parses any incoming raw string (QR content, shared link, deep link)
 * into a standardized ParsedUpiData object
 */
export function parseUpiUri(raw: string): ParsedUpiData | null {
  if (!raw || typeof raw !== 'string') return null;
  const trimmed = raw.trim();

  // 1. Direct UPI URI
  if (trimmed.toLowerCase().startsWith('upi://pay')) {
    const params = extractQueryParams(trimmed);
    const pa = params.get('pa') || '';
    if (!pa) return null;

    return {
      pa: decodeURIComponent(pa),
      pn: decodeURIComponent(params.get('pn') || ''),
      am: params.get('am') || '',
      tn: decodeURIComponent(params.get('tn') || ''),
      mc: params.get('mc') || '',
      tr: params.get('tr') || '',
    };
  }

  // 2. HTTP/HTTPS URLs (Razorpay or UPI links)
  if (trimmed.startsWith('https://') || trimmed.startsWith('http://')) {
    const rzpResult = parseRazorpayLink(trimmed);
    if (rzpResult.isValidRazorpay) {
      return rzpResult.data;
    }

    try {
      const url = new URL(trimmed);
      const params = url.searchParams;
      const pa = params.get('pa') || params.get('vpa') || '';

      if (pa) {
        return {
          pa: decodeURIComponent(pa),
          pn: decodeURIComponent(params.get('pn') || params.get('name') || ''),
          am: params.get('am') || params.get('amount') || '',
          tn: decodeURIComponent(params.get('tn') || params.get('note') || ''),
          mc: params.get('mc') || '',
          tr: params.get('tr') || '',
        };
      }
    } catch {
      return null;
    }
  }

  // 3. Raw UPI VPA entered by user (e.g. user@oksbi)
  if (isValidVpa(trimmed)) {
    return {
      pa: trimmed,
      pn: '',
      am: '',
      tn: '',
      mc: '',
      tr: '',
    };
  }

  return null;
}

/**
 * Validates whether a string matches a standard UPI VPA pattern (e.g. name@bank)
 */
export function isValidVpa(vpa: string): boolean {
  if (!vpa) return false;
  const regex = /^[a-zA-Z0-9.\-_]{2,256}@[a-zA-Z]{2,64}$/;
  return regex.test(vpa.trim());
}

/**
 * Validates whether a string is a valid 10-digit Indian mobile number
 */
export function isValidMobileNumber(phone: string): boolean {
  const clean = phone.replace(/[\s\-\+]/g, '');
  const digitsOnly = clean.startsWith('91') && clean.length === 12 ? clean.slice(2) : clean;
  return /^[6-9]\d{9}$/.test(digitsOnly);
}

/**
 * Convert 10-digit mobile number to popular UPI handle if VPA omitted
 */
export function mobileToVpa(phone: string): string {
  const clean = phone.replace(/[\s\-\+]/g, '');
  const num = clean.startsWith('91') && clean.length === 12 ? clean.slice(2) : clean;
  return `${num}@upi`;
}

/**
 * Helper to extract search params from custom URI scheme like upi://pay?pa=...
 */
function extractQueryParams(uri: string): URLSearchParams {
  const queryStart = uri.indexOf('?');
  if (queryStart === -1) return new URLSearchParams();
  return new URLSearchParams(uri.slice(queryStart + 1));
}

/**
 * Detect source of payment interaction
 */
export function detectSource(raw: string): PaymentSource {
  const trimmed = raw.trim().toLowerCase();
  if (trimmed.startsWith('upi://')) return 'deep_link';
  if (trimmed.includes('rzp.io') || trimmed.includes('razorpay.com')) return 'payment_link';
  if (trimmed.startsWith('http://') || trimmed.startsWith('https://')) return 'payment_link';
  return 'manual_upi';
}

/**
 * Builds standard UPI URI with all required parameters for intent routing
 */
export function buildUpiUri(
  vpa: string,
  name: string,
  amount: string | number,
  note: string,
): string {
  const params = new URLSearchParams();
  params.set('pa', vpa.trim());
  if (name) params.set('pn', name.trim());
  if (amount) {
    const formattedAmt = typeof amount === 'number' ? amount.toFixed(2) : amount;
    params.set('am', formattedAmt);
  }
  if (note) params.set('tn', note.trim());
  params.set('cu', 'INR');
  return `upi://pay?${params.toString()}`;
}
