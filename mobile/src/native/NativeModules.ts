import {NativeModules, Platform, Linking} from 'react-native';
import type {UpiApp} from '../types';
import {buildUpiUri} from '../utils/upi';

const {UpiLauncher} = NativeModules;

// Popular Indian UPI apps with package names and display details
export const KNOWN_UPI_APPS: UpiApp[] = [
  {
    packageName: 'com.google.android.apps.nbu.paisa.user',
    name: 'Google Pay',
    activity: 'com.google.android.apps.nbu.paisa.user.MainActivity',
  },
  {
    packageName: 'com.phonepe.app',
    name: 'PhonePe',
    activity: 'com.phonepe.app.ui.activity.MainActivity',
  },
  {
    packageName: 'net.one97.paytm',
    name: 'Paytm',
    activity: 'net.one97.paytm.landingpage.activity.AJRMainActivity',
  },
  {
    packageName: 'in.org.npci.upiapp',
    name: 'BHIM',
    activity: 'in.org.npci.upiapp.HomeActivity',
  },
  {
    packageName: 'in.amazon.mShop.android.shopping',
    name: 'Amazon Pay',
    activity: 'com.amazon.mShop.home.HomeActivity',
  },
  {
    packageName: 'com.cred.app',
    name: 'CRED UPI',
    activity: 'com.cred.app.MainActivity',
  },
];

/**
 * Retrieves installed UPI applications on the device
 * Falls back to default known UPI apps in emulator/debug mode
 */
export async function getInstalledUpiApps(): Promise<UpiApp[]> {
  if (Platform.OS === 'android' && UpiLauncher && typeof UpiLauncher.getInstalledUpiApps === 'function') {
    try {
      const apps: UpiApp[] = await UpiLauncher.getInstalledUpiApps();
      if (apps && apps.length > 0) {
        return apps;
      }
    } catch {
      // Fallback
    }
  }

  // Return standard UPI apps for testing/demo
  return KNOWN_UPI_APPS;
}

/** Returns only whether this number exists in the device address book. */
export async function isPhoneInContacts(phone: string): Promise<boolean> {
  if (Platform.OS !== 'android' || !UpiLauncher || typeof UpiLauncher.isPhoneInContacts !== 'function') {
    return false;
  }
  try {
    return Boolean(await UpiLauncher.isPhoneInContacts(phone));
  } catch {
    return false;
  }
}

/**
 * Launches selected UPI application with prefilled payment parameters
 */
export async function launchUpiApp(
  packageName: string,
  vpa: string,
  name: string,
  amount: string,
  note: string,
): Promise<boolean> {
  if (Platform.OS === 'android' && UpiLauncher && typeof UpiLauncher.launchUpiApp === 'function') {
    return await UpiLauncher.launchUpiApp(packageName, vpa, name, amount, note);
  }

  const upiUri = buildUpiUri(vpa, name, amount, note);
  try {
    const canOpen = await Linking.canOpenURL(upiUri);
    if (canOpen) {
      await Linking.openURL(upiUri);
      return true;
    }
  } catch {
    // Ignore error in emulator
  }

  return false;
}
