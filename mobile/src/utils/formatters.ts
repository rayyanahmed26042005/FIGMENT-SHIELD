import type {Decision} from '../types';
import {Colors} from '../theme/colors';

/**
 * Format numeric amount into INR Indian currency (e.g. ₹ 1,450.00)
 */
export function formatINR(amount: number | string): string {
  const num = typeof amount === 'string' ? parseFloat(amount) || 0 : amount;
  return '₹' + num.toLocaleString('en-IN', {
    minimumFractionDigits: num % 1 === 0 ? 0 : 2,
    maximumFractionDigits: 2,
  });
}

/**
 * Format timestamp into user friendly relative time or formatted date
 */
export function formatTransactionTime(isoString: string): string {
  try {
    const date = new Date(isoString);
    const now = new Date();
    const diffMs = now.getTime() - date.getTime();
    const diffMins = Math.floor(diffMs / (1000 * 60));
    const diffHours = Math.floor(diffMins / 60);
    const diffDays = Math.floor(diffHours / 24);

    if (diffMins < 1) return 'Just now';
    if (diffMins < 60) return `${diffMins}m ago`;
    if (diffHours < 24) return `${diffHours}h ago`;
    if (diffDays === 1) return 'Yesterday';
    if (diffDays < 7) return `${diffDays}d ago`;

    return date.toLocaleDateString('en-IN', {
      day: 'numeric',
      month: 'short',
      year: date.getFullYear() !== now.getFullYear() ? 'numeric' : undefined,
    });
  } catch {
    return 'Recently';
  }
}

/**
 * Format decision into color tokens and human labels
 */
export function getDecisionBadge(decision: Decision): {
  label: string;
  color: string;
  bgColor: string;
  darkBgColor: string;
} {
  switch (decision) {
    case 'ALLOW':
      return {
        label: 'Safe',
        color: Colors.success,
        bgColor: Colors.successLight,
        darkBgColor: '#064E3B',
      };
    case 'CHALLENGE':
      return {
        label: 'Suspicious',
        color: Colors.warning,
        bgColor: Colors.warningLight,
        darkBgColor: '#78350F',
      };
    case 'BLOCK':
      return {
        label: 'High Risk',
        color: Colors.danger,
        bgColor: Colors.dangerLight,
        darkBgColor: '#7F1D1D',
      };
    default:
      return {
        label: 'Unknown',
        color: Colors.gray500,
        bgColor: Colors.gray100,
        darkBgColor: Colors.gray800,
      };
  }
}

/**
 * Get risk score categorization
 */
export function getRiskLevel(score: number): {
  level: 'LOW' | 'MEDIUM' | 'HIGH';
  title: string;
  color: string;
  description: string;
} {
  if (score < 40) {
    return {
      level: 'LOW',
      title: 'Payment Looks Safe',
      color: Colors.success,
      description: 'Zero suspicious signals detected across biometric, pattern, and network graphs.',
    };
  }
  if (score < 75) {
    return {
      level: 'MEDIUM',
      title: 'Suspicious Transaction',
      color: Colors.warning,
      description: 'Unusual patterns detected. Please review receiver details and confirm you trust them.',
    };
  }
  return {
    level: 'HIGH',
    title: 'High-Risk Payment Flagged',
    color: Colors.danger,
    description: 'Strong fraudulent signals detected matching known scam vectors or blacklisted merchants.',
  };
}
