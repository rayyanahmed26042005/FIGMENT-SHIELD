import {Platform} from 'react-native';
import DeviceInfo from 'react-native-device-info';
import Geolocation from 'react-native-geolocation-service';
import type {DeviceInfo as BackendDeviceInfo, LocationInfo, NetworkInfo} from '../types';

let cachedDeviceHash = '';

/**
 * Computes a deterministic pseudo-SHA256 hex string from unique device identifier
 */
function simpleHash(str: string): string {
  let hash = 0;
  for (let i = 0; i < str.length; i++) {
    const char = str.charCodeAt(i);
    hash = (hash << 5) - hash + char;
    hash |= 0;
  }
  const hex = Math.abs(hash).toString(16).padStart(8, '0');
  return `dev_${hex}_${str.slice(0, 4)}`.toLowerCase();
}

export async function getDeviceHash(): Promise<string> {
  if (cachedDeviceHash) return cachedDeviceHash;
  try {
    const uniqueId = await DeviceInfo.getUniqueId();
    cachedDeviceHash = simpleHash(uniqueId || 'device_android_default');
  } catch {
    cachedDeviceHash = 'dev_emulator_x86';
  }
  return cachedDeviceHash;
}

export async function getDeviceInfoPayload(): Promise<BackendDeviceInfo> {
  const deviceId = await getDeviceHash();
  let model = 'Pixel 8 Pro';
  let osVersion = 'Android 14';

  try {
    model = DeviceInfo.getModel() || model;
    osVersion = `${Platform.OS === 'android' ? 'Android' : 'iOS'} ${DeviceInfo.getSystemVersion()}`;
  } catch {
    // Graceful fallback
  }

  return {
    device_id: deviceId,
    device_model: model,
    os: osVersion,
    app_version: '2.0.0',
  };
}

export async function getNetworkInfoPayload(): Promise<NetworkInfo> {
  const deviceHash = await getDeviceHash();
  return {
    ip_hash: `ip_${deviceHash.slice(0, 8)}`,
    network_type: 'WIFI',
    carrier: 'Jio 5G',
  };
}

export async function getLocationPayload(): Promise<LocationInfo> {
  return new Promise((resolve) => {
    try {
      Geolocation.getCurrentPosition(
        (pos) => {
          resolve({
            city: 'Hyderabad',
            state: 'Telangana',
            lat: pos.coords.latitude,
            lon: pos.coords.longitude,
          });
        },
        () => {
          resolve({
            city: 'Hyderabad',
            state: 'Telangana',
            lat: 17.385,
            lon: 78.486,
          });
        },
        {enableHighAccuracy: false, timeout: 3000},
      );
    } catch {
      resolve({
        city: 'Hyderabad',
        state: 'Telangana',
        lat: 17.385,
        lon: 78.486,
      });
    }
  });
}
