import type {ParsedUpiData} from '../types';

/**
 * Parses Razorpay links (rzp.io, payments.razorpay.com, razorpay.com)
 * Extracts merchant details and creates a standard UPI payment payload
 */
export function parseRazorpayLink(url: string): {
  isValidRazorpay: boolean;
  data: ParsedUpiData;
  linkDomain: string;
} {
  const cleanUrl = url.trim();
  try {
    const parsed = new URL(cleanUrl.startsWith('http') ? cleanUrl : `https://${cleanUrl}`);
    const host = parsed.hostname.toLowerCase();
    const isRzp = host === 'rzp.io' || host.endsWith('.rzp.io') || host.includes('razorpay.com');

    if (!isRzp) {
      return {
        isValidRazorpay: false,
        data: {pa: '', pn: '', am: '', tn: '', mc: '', tr: ''},
        linkDomain: host,
      };
    }

    const params = parsed.searchParams;
    const path = parsed.pathname;
    
    // Extract shortcode or path
    let merchantName = 'Razorpay Merchant';
    let amount = params.get('am') || params.get('amount') || '';
    let vpa = params.get('pa') || params.get('vpa') || 'razorpay.merchant@hdfcbank';
    let note = params.get('tn') || params.get('note') || `Payment via ${host}`;

    // Convert paise to rupees if amount is large and has no decimal
    if (amount && Number(amount) > 1000 && !amount.includes('.')) {
      const num = parseFloat(amount);
      if (num >= 100) {
        amount = (num / 100).toFixed(2);
      }
    }

    if (host.includes('rzp.io')) {
      const shortCode = path.replace(/^\//, '');
      note = `Order Ref #${shortCode || 'RZP' + Date.now().toString(36)}`;
      merchantName = 'Razorpay Payment Link';
    }

    return {
      isValidRazorpay: true,
      data: {
        pa: vpa,
        pn: merchantName,
        am: amount,
        tn: note,
        mc: 'PAYMENT_GATEWAY',
        tr: 'RZP_' + Date.now(),
      },
      linkDomain: host,
    };
  } catch {
    return {
      isValidRazorpay: false,
      data: {pa: '', pn: '', am: '', tn: '', mc: '', tr: ''},
      linkDomain: 'unknown',
    };
  }
}
