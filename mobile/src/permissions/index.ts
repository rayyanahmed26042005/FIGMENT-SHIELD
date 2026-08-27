import {Platform, PermissionsAndroid, Permission} from 'react-native';

export async function requestCameraPermission(): Promise<boolean> {
  if (Platform.OS !== 'android') return true;
  try {
    const permission = PermissionsAndroid.PERMISSIONS.CAMERA;
    if (!permission) return true;
    const granted = await PermissionsAndroid.request(permission, {
      title: 'Camera Permission',
      message: 'FIGMENT needs camera access to scan UPI and Razorpay QR codes',
      buttonPositive: 'Allow',
    });
    return granted === PermissionsAndroid.RESULTS.GRANTED;
  } catch {
    return false;
  }
}

/** Ask only when the payer enters a mobile number to check that recipient. */
export async function requestContactsPermission(): Promise<boolean> {
  if (Platform.OS !== 'android') return false;
  try {
    const permission = PermissionsAndroid.PERMISSIONS.READ_CONTACTS;
    if (!permission) return false;
    const granted = await PermissionsAndroid.request(permission, {
      title: 'Check saved contacts',
      message: 'FIGMENT checks whether this mobile number is in your contacts. Contact names and numbers never leave your device.',
      buttonPositive: 'Allow',
    });
    return granted === PermissionsAndroid.RESULTS.GRANTED;
  } catch {
    return false;
  }
}

export async function requestLocationPermission(): Promise<boolean> {
  if (Platform.OS !== 'android') return true;
  try {
    const permission = PermissionsAndroid.PERMISSIONS.ACCESS_FINE_LOCATION;
    if (!permission) return true;
    const granted = await PermissionsAndroid.request(permission, {
      title: 'Location Permission',
      message: 'FIGMENT uses city-level location for transaction risk analysis',
      buttonPositive: 'Allow',
    });
    return granted === PermissionsAndroid.RESULTS.GRANTED;
  } catch {
    return false;
  }
}

export async function requestNotificationPermission(): Promise<boolean> {
  if (Platform.OS !== 'android') return true;
  try {
    const sdk = parseInt(Platform.Version.toString(), 10);
    if (sdk < 33) return true;
    const permission = PermissionsAndroid.PERMISSIONS.POST_NOTIFICATIONS;
    if (!permission) return true;
    const granted = await PermissionsAndroid.request(permission, {
      title: 'Notification Alert',
      message: 'Get real-time fraud alerts when high-risk transactions are detected',
      buttonPositive: 'Allow',
    });
    return granted === PermissionsAndroid.RESULTS.GRANTED;
  } catch {
    return false;
  }
}
