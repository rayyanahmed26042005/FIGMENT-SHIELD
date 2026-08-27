import React, {useState, useEffect} from 'react';
import {
  View,
  Text,
  StyleSheet,
  TextInput,
  TouchableOpacity,
  ScrollView,
  Alert,
} from 'react-native';
import {useNavigation, useRoute, RouteProp} from '@react-navigation/native';
import type {NativeStackNavigationProp} from '@react-navigation/native-stack';
import {useAppStore} from '../store';
import {Colors, Spacing, FontSize, Radius, Shadows} from '../theme';
import type {RootStackParamList, PaymentSession} from '../types';
import {parseUpiUri, detectSource} from '../utils/upi';
import {parseRazorpayLink} from '../services/razorpay';
import {
  ArrowLeftIcon,
  LinkIcon,
  CopyIcon,
  ShieldCheckIcon,
  AlertTriangleIcon,
} from '../components/common/Icons';
import {Button} from '../components/common/Button';
import {formatINR} from '../utils/formatters';

type NavigationProp = NativeStackNavigationProp<RootStackParamList>;
type RouteProps = RouteProp<RootStackParamList, 'PaymentLink'>;

export const PaymentLinkScreen: React.FC = () => {
  const navigation = useNavigation<NavigationProp>();
  const route = useRoute<RouteProps>();
  const {theme} = useAppStore();

  const [inputUrl, setInputUrl] = useState(route.params?.prefillUrl || '');
  const [parsedPreview, setParsedPreview] = useState<{
    merchant: string;
    vpa: string;
    amount: string;
    note: string;
    source: string;
    isRazorpay: boolean;
  } | null>(null);

  useEffect(() => {
    if (route.params?.prefillUrl) {
      handleParseUrl(route.params.prefillUrl);
    }
  }, [route.params]);

  const handleParseUrl = (url: string) => {
    setInputUrl(url);
    const clean = url.trim();
    if (!clean) {
      setParsedPreview(null);
      return;
    }

    const rzpResult = parseRazorpayLink(clean);
    if (rzpResult.isValidRazorpay) {
      setParsedPreview({
        merchant: rzpResult.data.pn || 'Razorpay Merchant',
        vpa: rzpResult.data.pa || 'razorpay@icici',
        amount: rzpResult.data.am || '150.00',
        note: rzpResult.data.tn || 'Razorpay Payment',
        source: 'Razorpay Gateway',
        isRazorpay: true,
      });
      return;
    }

    const upiData = parseUpiUri(clean);
    if (upiData && upiData.pa) {
      setParsedPreview({
        merchant: upiData.pn || upiData.pa.split('@')[0] || 'UPI Merchant',
        vpa: upiData.pa,
        amount: upiData.am || '100.00',
        note: upiData.tn || 'Link Payment',
        source: 'UPI Link',
        isRazorpay: false,
      });
      return;
    }

    setParsedPreview(null);
  };

  const handleProceed = () => {
    if (!parsedPreview) {
      Alert.alert('Invalid Link', 'Please enter a valid Razorpay (rzp.io) or UPI link.');
      return;
    }

    const session: PaymentSession = {
      receiverVpa: parsedPreview.vpa,
      receiverName: parsedPreview.merchant,
      merchantName: parsedPreview.merchant,
      amount: parseFloat(parsedPreview.amount) || 100.0,
      note: parsedPreview.note,
      source: 'payment_link',
      qrSource: null,
      linkDomain: parsedPreview.isRazorpay ? 'rzp.io' : 'upi_link',
      // Do not reconstruct a Razorpay payment link as a made-up UPI intent.
      // Its hosted checkout is the source of truth for its order and payee.
      paymentUrl: parsedPreview.isRazorpay ? inputUrl.trim() : null,
    };

    navigation.navigate('PaymentReview', {session});
  };

  const sampleLinks = [
    {
      label: 'Razorpay Invoice (rzp.io/l/inv_3819)',
      url: 'https://rzp.io/l/inv_3819?am=1299.00&pn=Decathlon%20India&tn=Sports%20Gear',
    },
    {
      label: 'WhatsApp UPI Link (upi://pay)',
      url: 'upi://pay?pa=hostel.split@axisbank&pn=Ananya%20Sharma&am=450.00&tn=Electricity%20Bill%20Split',
    },
    {
      label: 'Razorpay Payment Gateway (payments.razorpay.com)',
      url: 'https://payments.razorpay.com/pay/rzp_checkout_9918?am=2500&pn=Coursera%20Course',
    },
  ];

  return (
    <View style={[styles.container, {backgroundColor: theme.colors.background}]}>
      {/* Top Header */}
      <View style={styles.header}>
        <TouchableOpacity
          onPress={() => navigation.goBack()}
          style={[styles.backBtn, {backgroundColor: theme.colors.surfaceVariant}]}>
          <ArrowLeftIcon size={20} color={theme.colors.text} />
        </TouchableOpacity>
        <Text style={[styles.title, {color: theme.colors.text}]}>Paste Payment Link</Text>
        <View style={styles.placeholder} />
      </View>

      <ScrollView contentContainerStyle={styles.content} keyboardShouldPersistTaps="handled">
        {/* Link Input Card */}
        <View
          style={[
            styles.inputCard,
            {backgroundColor: theme.colors.surface, borderColor: theme.colors.cardBorder},
          ]}>
          <View style={styles.inputHeader}>
            <Text style={[styles.inputLabel, {color: theme.colors.textSecondary}]}>
              PASTE PAYMENT LINK / URL
            </Text>
          </View>

          <TextInput
            style={[styles.textInput, {color: theme.colors.text}]}
            placeholder="e.g. https://rzp.io/l/..., upi://pay?pa=..."
            placeholderTextColor={theme.colors.textTertiary}
            value={inputUrl}
            onChangeText={handleParseUrl}
            autoCapitalize="none"
            autoCorrect={false}
            multiline
          />
        </View>

        {/* Parsed Metadata Card */}
        {parsedPreview ? (
          <View
            style={[
              styles.previewCard,
              {
                backgroundColor: theme.colors.surface,
                borderColor: theme.colors.primary,
              },
            ]}>
            <View style={styles.previewHeader}>
              <Text style={[styles.previewBadge, {color: theme.colors.primary}]}>
                ✓ {parsedPreview.source} DETECTED
              </Text>
            </View>

            <View style={styles.previewRow}>
              <Text style={[styles.rowLabel, {color: theme.colors.textSecondary}]}>
                Merchant:
              </Text>
              <Text style={[styles.rowValue, {color: theme.colors.text}]}>
                {parsedPreview.merchant}
              </Text>
            </View>

            <View style={styles.previewRow}>
              <Text style={[styles.rowLabel, {color: theme.colors.textSecondary}]}>
                Receiver VPA:
              </Text>
              <Text style={[styles.rowValue, {color: theme.colors.text}]}>
                {parsedPreview.vpa}
              </Text>
            </View>

            <View style={styles.previewRow}>
              <Text style={[styles.rowLabel, {color: theme.colors.textSecondary}]}>
                Amount:
              </Text>
              <Text style={[styles.rowValue, {color: Colors.primary, fontWeight: '800'}]}>
                {formatINR(parsedPreview.amount)}
              </Text>
            </View>

            <View style={styles.previewRow}>
              <Text style={[styles.rowLabel, {color: theme.colors.textSecondary}]}>
                Purpose / Note:
              </Text>
              <Text style={[styles.rowValue, {color: theme.colors.text}]}>
                {parsedPreview.note}
              </Text>
            </View>
          </View>
        ) : inputUrl ? (
          <View
            style={[
              styles.warnCard,
              {backgroundColor: theme.colors.warningLight, borderColor: Colors.warning},
            ]}>
            <AlertTriangleIcon size={18} color={Colors.warning} />
            <Text style={[styles.warnText, {color: Colors.warningDark}]}>
              Analyzing link... Enter a complete Razorpay or UPI payment URL.
            </Text>
          </View>
        ) : null}

        {/* Proceed Button */}
        <Button
          title="Verify & Inspect Risk"
          disabled={!parsedPreview}
          onPress={handleProceed}
          style={styles.proceedBtn}
        />

        {/* Sample Payment Links */}
        <Text style={[styles.sampleSectionTitle, {color: theme.colors.textSecondary}]}>
          SAMPLE PAYMENT LINKS (TAP TO PASTE)
        </Text>
        <View style={styles.sampleList}>
          {sampleLinks.map((s, idx) => (
            <TouchableOpacity
              key={`sample-link-${idx}`}
              activeOpacity={0.7}
              onPress={() => handleParseUrl(s.url)}
              style={[
                styles.sampleItem,
                {
                  backgroundColor: theme.colors.surface,
                  borderColor: theme.colors.cardBorder,
                },
              ]}>
              <LinkIcon size={16} color={theme.colors.primary} />
              <View style={styles.sampleTextCol}>
                <Text style={[styles.sampleLabel, {color: theme.colors.text}]}>
                  {s.label}
                </Text>
                <Text
                  style={[styles.sampleUrl, {color: theme.colors.textSecondary}]}
                  numberOfLines={1}>
                  {s.url}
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
  inputCard: {
    borderRadius: Radius.xl,
    padding: Spacing.md,
    borderWidth: 1,
    ...Shadows.sm,
  },
  inputHeader: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    marginBottom: Spacing.xs,
  },
  inputLabel: {
    fontSize: FontSize.xxs,
    fontWeight: '700',
    letterSpacing: 1,
  },
  textInput: {
    fontSize: FontSize.sm,
    fontWeight: '500',
    minHeight: 60,
  },
  previewCard: {
    borderRadius: Radius.xl,
    padding: Spacing.lg,
    borderWidth: 1.5,
    marginTop: Spacing.md,
    gap: Spacing.xs,
    ...Shadows.sm,
  },
  previewHeader: {
    marginBottom: Spacing.xs,
  },
  previewBadge: {
    fontSize: FontSize.xs,
    fontWeight: '800',
    letterSpacing: 0.5,
  },
  previewRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    paddingVertical: 2,
  },
  rowLabel: {
    fontSize: FontSize.xs,
  },
  rowValue: {
    fontSize: FontSize.xs,
    fontWeight: '600',
  },
  warnCard: {
    flexDirection: 'row',
    padding: Spacing.md,
    borderRadius: Radius.lg,
    borderWidth: 1,
    marginTop: Spacing.md,
    gap: Spacing.sm,
    alignItems: 'center',
  },
  warnText: {
    fontSize: FontSize.xs,
    flex: 1,
  },
  proceedBtn: {
    marginTop: Spacing.lg,
  },
  sampleSectionTitle: {
    fontSize: FontSize.xxs,
    fontWeight: '700',
    letterSpacing: 1,
    marginTop: Spacing.xl,
    marginBottom: Spacing.sm,
  },
  sampleList: {
    gap: Spacing.sm,
  },
  sampleItem: {
    flexDirection: 'row',
    alignItems: 'center',
    padding: Spacing.md,
    borderRadius: Radius.lg,
    borderWidth: 1,
    gap: Spacing.md,
  },
  sampleTextCol: {
    flex: 1,
  },
  sampleLabel: {
    fontSize: FontSize.xs,
    fontWeight: '700',
  },
  sampleUrl: {
    fontSize: FontSize.xxs,
    marginTop: 2,
  },
});
