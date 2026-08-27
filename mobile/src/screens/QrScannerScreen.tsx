import React, {useState, useEffect} from 'react';
import {
  View,
  Text,
  StyleSheet,
  TouchableOpacity,
  Alert,
  Platform,
  ScrollView,
} from 'react-native';
import {useNavigation} from '@react-navigation/native';
import type {NativeStackNavigationProp} from '@react-navigation/native-stack';
import {useAppStore} from '../store';
import {Colors, Spacing, FontSize, Radius, Shadows} from '../theme';
import type {RootStackParamList, PaymentSession} from '../types';
import {parseUpiUri} from '../utils/upi';
import {requestCameraPermission} from '../permissions';
import {
  QrCodeIcon,
  ZapIcon,
  AlertTriangleIcon,
  ArrowLeftIcon,
  ShieldCheckIcon,
} from '../components/common/Icons';
import {Button} from '../components/common/Button';

type NavigationProp = NativeStackNavigationProp<RootStackParamList>;

export const QrScannerScreen: React.FC = () => {
  const navigation = useNavigation<NavigationProp>();
  const {theme} = useAppStore();

  const [hasPermission, setHasPermission] = useState<boolean | null>(null);
  const [scanError, setScanError] = useState<string | null>(null);

  useEffect(() => {
    checkPermission();
  }, []);

  const checkPermission = async () => {
    const granted = await requestCameraPermission();
    setHasPermission(granted);
  };

  const handleProcessQrString = (rawQr: string) => {
    setScanError(null);
    const parsed = parseUpiUri(rawQr);

    if (!parsed || !parsed.pa) {
      setScanError('Invalid or unsupported QR Code. Must be a valid UPI or Razorpay QR.');
      return;
    }

    const session: PaymentSession = {
      receiverVpa: parsed.pa,
      receiverName: parsed.pn || 'QR Merchant',
      merchantName: parsed.pn || parsed.pa.split('@')[0] || 'QR Merchant',
      amount: parsed.am ? parseFloat(parsed.am) : 100.0,
      note: parsed.tn || 'QR Scan Payment',
      source: 'qr_scan',
      qrSource: 'standard_bhim_qr',
      linkDomain: null,
    };

    navigation.navigate('PaymentReview', {session});
  };

  const sampleQrs = [
    {
      title: 'Swiggy Merchant QR (Safe)',
      raw: 'upi://pay?pa=swiggy@icici&pn=Swiggy%20India&am=249.50&cu=INR&tn=Food%20Order%20482',
      color: Colors.success,
    },
    {
      title: 'Unknown QR Scam (Suspicious)',
      raw: 'upi://pay?pa=win.jackpot.bonus@ybl&pn=Jackpot%20Rewards&am=1500&cu=INR&tn=Prize%20Claim%20Fee',
      color: Colors.warning,
    },
    {
      title: 'Tampered Blacklist QR (High Risk)',
      raw: 'upi://pay?pa=scam.lottery.claim@paytm&pn=Lottery%20Department&am=9999&cu=INR&tn=URGENT%20REFUND%20PROCESSING',
      color: Colors.danger,
    },
  ];

  return (
    <View style={[styles.container, {backgroundColor: theme.colors.background}]}>
      {/* Header */}
      <View style={styles.header}>
        <TouchableOpacity
          onPress={() => navigation.goBack()}
          style={[styles.backBtn, {backgroundColor: theme.colors.surfaceVariant}]}>
          <ArrowLeftIcon size={20} color={theme.colors.text} />
        </TouchableOpacity>
        <Text style={[styles.title, {color: theme.colors.text}]}>Scan UPI QR Code</Text>
        <View style={styles.placeholder} />
      </View>

      <ScrollView contentContainerStyle={styles.content} showsVerticalScrollIndicator={false}>
        {/* Scanner Viewfinder Box */}
        <View style={styles.viewfinderContainer}>
          <View style={[styles.viewfinder, {borderColor: Colors.primary}]}>
            {/* Viewfinder Corners */}
            <View style={[styles.corner, styles.cornerTL, {borderColor: Colors.primary}]} />
            <View style={[styles.corner, styles.cornerTR, {borderColor: Colors.primary}]} />
            <View style={[styles.corner, styles.cornerBL, {borderColor: Colors.primary}]} />
            <View style={[styles.corner, styles.cornerBR, {borderColor: Colors.primary}]} />

            <View style={styles.scannerCenter}>
              <QrCodeIcon size={72} color={Colors.primaryLight} />
              <Text style={[styles.scannerHint, {color: theme.colors.textSecondary}]}>
                Point camera at any UPI or Razorpay QR code
              </Text>
            </View>
          </View>
        </View>

        {/* Invalid QR Error Banner */}
        {scanError && (
          <View
            style={[
              styles.errorCard,
              {backgroundColor: theme.colors.dangerLight, borderColor: Colors.danger},
            ]}>
            <AlertTriangleIcon size={20} color={Colors.danger} />
            <View style={styles.errorTextCol}>
              <Text style={[styles.errorTitle, {color: Colors.danger}]}>
                QR Recognition Failed
              </Text>
              <Text style={[styles.errorDesc, {color: Colors.dangerDark}]}>
                {scanError}
              </Text>
            </View>
          </View>
        )}

        {/* Protection Info */}
        <View
          style={[
            styles.infoCard,
            {backgroundColor: theme.colors.surfaceVariant, borderColor: theme.colors.border},
          ]}>
          <ShieldCheckIcon size={20} color={Colors.primary} />
          <Text style={[styles.infoText, {color: theme.colors.text}]}>
            FIGMENT scans QR payloads for spoofed VPAs, fake URLs, and blacklisted merchant accounts before opening Google Pay.
          </Text>
        </View>

        {/* Simulated QR Test Actions (Buildathon Demo) */}
        <Text style={[styles.testSectionTitle, {color: theme.colors.textSecondary}]}>
          TEST MODE: SIMULATE QR SCANS (FOR DEMO / EMULATOR)
        </Text>

        <View style={styles.testList}>
          {sampleQrs.map((item, idx) => (
            <TouchableOpacity
              key={`sample-qr-${idx}`}
              activeOpacity={0.7}
              onPress={() => handleProcessQrString(item.raw)}
              style={[
                styles.testItem,
                {
                  backgroundColor: theme.colors.surface,
                  borderColor: theme.colors.cardBorder,
                },
              ]}>
              <View style={[styles.testDot, {backgroundColor: item.color}]} />
              <View style={styles.testTextCol}>
                <Text style={[styles.testTitle, {color: theme.colors.text}]}>
                  {item.title}
                </Text>
                <Text
                  style={[styles.testPayload, {color: theme.colors.textSecondary}]}
                  numberOfLines={1}>
                  {item.raw}
                </Text>
              </View>
            </TouchableOpacity>
          ))}
        </View>
      </ScrollView>
    </View>
  );
};

const styles = StyleSheet.create({
  container: {
    flex: 1,
  },
  header: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    paddingHorizontal: Spacing.lg,
    paddingVertical: Spacing.md,
  },
  backBtn: {
    width: 40,
    height: 40,
    borderRadius: Radius.full,
    alignItems: 'center',
    justifyContent: 'center',
  },
  title: {
    fontSize: FontSize.lg,
    fontWeight: '700',
  },
  placeholder: {
    width: 40,
  },
  content: {
    padding: Spacing.lg,
    paddingBottom: Spacing.xxxl,
  },
  viewfinderContainer: {
    alignItems: 'center',
    marginVertical: Spacing.md,
  },
  viewfinder: {
    width: 260,
    height: 260,
    borderRadius: Radius.xl,
    backgroundColor: 'rgba(91, 61, 245, 0.05)',
    alignItems: 'center',
    justifyContent: 'center',
    position: 'relative',
    borderWidth: 1,
  },
  corner: {
    position: 'absolute',
    width: 28,
    height: 28,
    borderWidth: 4,
  },
  cornerTL: {
    top: -2,
    left: -2,
    borderRightWidth: 0,
    borderBottomWidth: 0,
    borderTopLeftRadius: Radius.md,
  },
  cornerTR: {
    top: -2,
    right: -2,
    borderLeftWidth: 0,
    borderBottomWidth: 0,
    borderTopRightRadius: Radius.md,
  },
  cornerBL: {
    bottom: -2,
    left: -2,
    borderRightWidth: 0,
    borderTopWidth: 0,
    borderBottomLeftRadius: Radius.md,
  },
  cornerBR: {
    bottom: -2,
    right: -2,
    borderLeftWidth: 0,
    borderTopWidth: 0,
    borderBottomRightRadius: Radius.md,
  },
  scannerCenter: {
    alignItems: 'center',
    paddingHorizontal: Spacing.lg,
  },
  scannerHint: {
    fontSize: FontSize.xs,
    textAlign: 'center',
    marginTop: Spacing.md,
    lineHeight: 18,
  },
  errorCard: {
    flexDirection: 'row',
    padding: Spacing.md,
    borderRadius: Radius.lg,
    borderWidth: 1,
    gap: Spacing.sm,
    marginBottom: Spacing.md,
  },
  errorTextCol: {
    flex: 1,
  },
  errorTitle: {
    fontSize: FontSize.xs,
    fontWeight: '700',
  },
  errorDesc: {
    fontSize: FontSize.xxs,
    marginTop: 2,
  },
  infoCard: {
    flexDirection: 'row',
    padding: Spacing.md,
    borderRadius: Radius.lg,
    borderWidth: 1,
    gap: Spacing.sm,
    marginBottom: Spacing.lg,
    alignItems: 'center',
  },
  infoText: {
    fontSize: FontSize.xs,
    flex: 1,
    lineHeight: 18,
  },
  testSectionTitle: {
    fontSize: FontSize.xxs,
    fontWeight: '700',
    letterSpacing: 1,
    marginBottom: Spacing.sm,
  },
  testList: {
    gap: Spacing.sm,
  },
  testItem: {
    flexDirection: 'row',
    alignItems: 'center',
    padding: Spacing.md,
    borderRadius: Radius.lg,
    borderWidth: 1,
  },
  testDot: {
    width: 12,
    height: 12,
    borderRadius: Radius.full,
    marginRight: Spacing.md,
  },
  testTextCol: {
    flex: 1,
  },
  testTitle: {
    fontSize: FontSize.sm,
    fontWeight: '700',
  },
  testPayload: {
    fontSize: FontSize.xxs,
    marginTop: 2,
  },
});
