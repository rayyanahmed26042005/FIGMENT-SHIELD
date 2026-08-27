import React, {useState, useEffect, useRef} from 'react';
import {
  View,
  Text,
  StyleSheet,
  TextInput,
  TouchableOpacity,
  ScrollView,
  Animated,
  Alert,
} from 'react-native';
import {useNavigation, useRoute, RouteProp} from '@react-navigation/native';
import type {NativeStackNavigationProp} from '@react-navigation/native-stack';
import {useAppStore} from '../store';
import {Colors, Spacing, FontSize, Radius, Shadows} from '../theme';
import type {RootStackParamList, PaymentSession} from '../types';
import {telemetry} from '../utils/telemetry';
import {isValidVpa, isValidMobileNumber, mobileToVpa} from '../utils/upi';
import {ArrowLeftIcon, UserIcon, ShieldCheckIcon} from '../components/common/Icons';
import {NumericKeypad} from '../components/common/NumericKeypad';
import {Button} from '../components/common/Button';

type NavigationProp = NativeStackNavigationProp<RootStackParamList>;
type RouteProps = RouteProp<RootStackParamList, 'PayManual'>;

export const PayManualScreen: React.FC = () => {
  const navigation = useNavigation<NavigationProp>();
  const route = useRoute<RouteProps>();
  const {theme, isFirstReceiver} = useAppStore();

  const [inputMode, setInputMode] = useState<'vpa' | 'mobile'>('vpa');
  const [receiverInput, setReceiverInput] = useState(route.params?.prefillVpa || '');
  const [receiverName, setReceiverName] = useState(route.params?.prefillName || '');
  const [amountStr, setAmountStr] = useState(
    route.params?.prefillAmount ? route.params.prefillAmount.toString() : '',
  );
  const [note, setNote] = useState('');
  const [activeStep, setActiveStep] = useState<'details' | 'amount'>('details');

  const animatedAmountScale = useRef(new Animated.Value(1)).current;

  useEffect(() => {
    telemetry.reset();
    telemetry.onScreenOpen();

    if (route.params?.prefillVpa) {
      setReceiverInput(route.params.prefillVpa);
      if (route.params.prefillAmount) {
        setAmountStr(route.params.prefillAmount.toString());
        telemetry.startPaymentEntry();
        setActiveStep('amount');
      }
    }
  }, [route.params]);

  const triggerAmountBounce = () => {
    Animated.sequence([
      Animated.timing(animatedAmountScale, {toValue: 1.1, duration: 80, useNativeDriver: true}),
      Animated.timing(animatedAmountScale, {toValue: 1.0, duration: 80, useNativeDriver: true}),
    ]).start();
  };

  const handleDigitPress = (digit: string) => {
    telemetry.onAmountEditStart();
    telemetry.onKeystroke(digit);

    if (amountStr.length >= 7) return; // Prevent absurdly large inputs
    if (amountStr === '0') {
      setAmountStr(digit);
    } else {
      setAmountStr(prev => prev + digit);
    }
    triggerAmountBounce();
  };

  const handleDotPress = () => {
    telemetry.onKeystroke('.');
    if (!amountStr.includes('.')) {
      setAmountStr(prev => (prev === '' ? '0.' : prev + '.'));
    }
  };

  const handleBackspacePress = () => {
    telemetry.onBackspace();
    if (amountStr.length > 0) {
      setAmountStr(prev => prev.slice(0, -1));
      triggerAmountBounce();
    }
  };

  const handleProceedToAmount = () => {
    const trimmed = receiverInput.trim();
    if (!trimmed) {
      Alert.alert('Invalid Input', 'Please enter a UPI ID or Mobile Number.');
      return;
    }

    if (inputMode === 'vpa' && !isValidVpa(trimmed)) {
      Alert.alert('Invalid UPI ID', 'Please enter a valid format, e.g. merchant@upi');
      return;
    }

    if (inputMode === 'mobile' && !isValidMobileNumber(trimmed)) {
      Alert.alert('Invalid Mobile Number', 'Please enter a valid 10-digit Indian phone number.');
      return;
    }

    telemetry.startPaymentEntry();
    setActiveStep('amount');
  };

  const handleProceedToReview = () => {
    const numAmount = parseFloat(amountStr);
    if (!numAmount || numAmount <= 0) {
      Alert.alert('Enter Amount', 'Please specify a valid payment amount.');
      return;
    }

    const finalVpa =
      inputMode === 'mobile' ? mobileToVpa(receiverInput.trim()) : receiverInput.trim();

    const session: PaymentSession = {
      receiverVpa: finalVpa,
      receiverName: receiverName.trim() || 'Verified Receiver',
      merchantName: receiverName.trim() || finalVpa.split('@')[0] || 'UPI Merchant',
      amount: numAmount,
      note: note.trim(),
      source: 'manual_upi',
      qrSource: null,
      linkDomain: null,
    };

    const telemetryData = telemetry.getInteractionInfo();

    navigation.navigate('PaymentReview', {
      session,
      telemetryData,
    });
  };

  return (
    <View style={[styles.container, {backgroundColor: theme.colors.background}]}>
      {/* Top App Bar */}
      <View style={styles.topBar}>
        <TouchableOpacity
          onPress={() => {
            if (activeStep === 'amount' && !route.params?.prefillAmount) {
              setActiveStep('details');
            } else {
              navigation.goBack();
            }
          }}
          style={[styles.backBtn, {backgroundColor: theme.colors.surfaceVariant}]}>
          <ArrowLeftIcon size={20} color={theme.colors.text} />
        </TouchableOpacity>

        <Text style={[styles.screenTitle, {color: theme.colors.text}]}>
          {activeStep === 'details' ? 'Pay to Contact / UPI' : 'Enter Amount'}
        </Text>

        <View style={styles.rightPlaceholder} />
      </View>

      {activeStep === 'details' ? (
        <ScrollView contentContainerStyle={styles.detailsContent} keyboardShouldPersistTaps="handled">
          {/* Mode Switcher Tabs */}
          <View
            style={[
              styles.tabSelector,
              {backgroundColor: theme.dark ? Colors.gray800 : Colors.gray200},
            ]}>
            <TouchableOpacity
              onPress={() => {
                telemetry.onFocusChange();
                setInputMode('vpa');
              }}
              style={[
                styles.tabItem,
                inputMode === 'vpa' && {backgroundColor: theme.colors.surface},
              ]}>
              <Text
                style={[
                  styles.tabText,
                  {color: inputMode === 'vpa' ? theme.colors.primary : theme.colors.textSecondary},
                ]}>
                UPI ID (VPA)
              </Text>
            </TouchableOpacity>

            <TouchableOpacity
              onPress={() => {
                telemetry.onFocusChange();
                setInputMode('mobile');
              }}
              style={[
                styles.tabItem,
                inputMode === 'mobile' && {backgroundColor: theme.colors.surface},
              ]}>
              <Text
                style={[
                  styles.tabText,
                  {
                    color:
                      inputMode === 'mobile' ? theme.colors.primary : theme.colors.textSecondary,
                  },
                ]}>
                Mobile Number
              </Text>
            </TouchableOpacity>
          </View>

          {/* Receiver Input Card */}
          <View
            style={[
              styles.inputCard,
              {
                backgroundColor: theme.colors.surface,
                borderColor: theme.colors.cardBorder,
              },
            ]}>
            <Text style={[styles.inputLabel, {color: theme.colors.textSecondary}]}>
              {inputMode === 'vpa' ? 'RECEIVER UPI ID' : '10-DIGIT MOBILE NUMBER'}
            </Text>
            <TextInput
              style={[styles.textInput, {color: theme.colors.text}]}
              placeholder={inputMode === 'vpa' ? 'e.g. name@oksbi or merchant@icici' : 'e.g. 9876543210'}
              placeholderTextColor={theme.colors.textTertiary}
              value={receiverInput}
              autoCapitalize="none"
              autoCorrect={false}
              keyboardType={inputMode === 'mobile' ? 'phone-pad' : 'email-address'}
              onChangeText={val => {
                telemetry.onReceiverEdit();
                telemetry.onKeystroke('char');
                setReceiverInput(val);
              }}
            />
          </View>

          {/* Optional Receiver Display Name */}
          <View
            style={[
              styles.inputCard,
              {
                backgroundColor: theme.colors.surface,
                borderColor: theme.colors.cardBorder,
              },
            ]}>
            <Text style={[styles.inputLabel, {color: theme.colors.textSecondary}]}>
              RECEIVER / MERCHANT NAME (OPTIONAL)
            </Text>
            <TextInput
              style={[styles.textInput, {color: theme.colors.text}]}
              placeholder="e.g. Swiggy, Rohit Sharma"
              placeholderTextColor={theme.colors.textTertiary}
              value={receiverName}
              onChangeText={val => {
                telemetry.onKeystroke('char');
                setReceiverName(val);
              }}
            />
          </View>

          {/* Note Input */}
          <View
            style={[
              styles.inputCard,
              {
                backgroundColor: theme.colors.surface,
                borderColor: theme.colors.cardBorder,
              },
            ]}>
            <Text style={[styles.inputLabel, {color: theme.colors.textSecondary}]}>
              TRANSACTION NOTE / MESSAGE
            </Text>
            <TextInput
              style={[styles.textInput, {color: theme.colors.text}]}
              placeholder="e.g. Lunch split, Project fee"
              placeholderTextColor={theme.colors.textTertiary}
              value={note}
              onChangeText={val => {
                telemetry.onNoteEdit();
                telemetry.onKeystroke('char');
                setNote(val);
              }}
            />
          </View>

          {/* Telemetry Security Guarantee Banner */}
          <View
            style={[
              styles.telemetryBanner,
              {backgroundColor: theme.colors.primarySurface},
            ]}>
            <ShieldCheckIcon size={20} color={theme.colors.primary} />
            <Text style={[styles.telemetryText, {color: theme.colors.primary}]}>
              FIGMENT behavior telemetry is active for payment-safety checks.
            </Text>
          </View>

          {/* Proceed Button */}
          <Button
            title="Continue to Amount"
            onPress={handleProceedToAmount}
            style={styles.continueBtn}
          />
        </ScrollView>
      ) : (
        <View style={styles.amountStepContainer}>
          {/* Receiver Pill */}
          <View
            style={[
              styles.receiverPill,
              {backgroundColor: theme.colors.surfaceVariant},
            ]}>
            <View style={styles.receiverAvatarSmall}>
              <UserIcon size={16} color={theme.colors.primary} />
            </View>
            <Text style={[styles.receiverPillText, {color: theme.colors.text}]}>
              Paying {receiverName || receiverInput}
            </Text>
          </View>

          {/* Animated Rupee Display */}
          <View style={styles.rupeeDisplayContainer}>
            <Animated.View
              style={[
                styles.amountRow,
                {transform: [{scale: animatedAmountScale}]},
              ]}>
              <Text style={[styles.currencySymbol, {color: theme.colors.text}]}>₹</Text>
              <Text style={[styles.amountValue, {color: theme.colors.text}]}>
                {amountStr || '0'}
              </Text>
            </Animated.View>
            {note ? (
              <Text style={[styles.notePreview, {color: theme.colors.textSecondary}]}>
                "{note}"
              </Text>
            ) : null}
          </View>

          {/* Numeric Keypad */}
          <NumericKeypad
            onDigitPress={handleDigitPress}
            onBackspacePress={handleBackspacePress}
            onDotPress={handleDotPress}
          />

          {/* Pay Button */}
          <View style={styles.payBtnContainer}>
            <Button
              title={`Pay ₹${amountStr || '0'}`}
              disabled={!parseFloat(amountStr)}
              onPress={handleProceedToReview}
              variant="primary"
            />
          </View>
        </View>
      )}
    </View>
  );
};

const styles = StyleSheet.create({
  container: {
    flex: 1,
  },
  topBar: {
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
  screenTitle: {
    fontSize: FontSize.lg,
    fontWeight: '700',
  },
  rightPlaceholder: {
    width: 40,
  },
  detailsContent: {
    padding: Spacing.lg,
    gap: Spacing.md,
  },
  tabSelector: {
    flexDirection: 'row',
    borderRadius: Radius.lg,
    padding: 4,
    marginBottom: Spacing.sm,
  },
  tabItem: {
    flex: 1,
    paddingVertical: Spacing.sm + 2,
    alignItems: 'center',
    borderRadius: Radius.md,
  },
  tabText: {
    fontSize: FontSize.sm,
    fontWeight: '700',
  },
  inputCard: {
    borderRadius: Radius.xl,
    padding: Spacing.md,
    borderWidth: 1,
    ...Shadows.sm,
  },
  inputLabel: {
    fontSize: FontSize.xxs,
    fontWeight: '700',
    letterSpacing: 1,
    marginBottom: Spacing.xs,
  },
  textInput: {
    fontSize: FontSize.md,
    fontWeight: '600',
    paddingVertical: Spacing.xs,
  },
  telemetryBanner: {
    flexDirection: 'row',
    alignItems: 'center',
    padding: Spacing.md,
    borderRadius: Radius.lg,
    gap: Spacing.sm,
    marginTop: Spacing.xs,
  },
  telemetryText: {
    fontSize: FontSize.xs,
    fontWeight: '600',
    flex: 1,
  },
  continueBtn: {
    marginTop: Spacing.lg,
  },
  amountStepContainer: {
    flex: 1,
    justifyContent: 'space-between',
    paddingHorizontal: Spacing.lg,
    paddingBottom: Spacing.xl,
  },
  receiverPill: {
    flexDirection: 'row',
    alignItems: 'center',
    alignSelf: 'center',
    paddingHorizontal: Spacing.md,
    paddingVertical: Spacing.xs + 2,
    borderRadius: Radius.full,
    gap: Spacing.sm,
    marginTop: Spacing.sm,
  },
  receiverAvatarSmall: {
    width: 24,
    height: 24,
    borderRadius: Radius.full,
    alignItems: 'center',
    justifyContent: 'center',
  },
  receiverPillText: {
    fontSize: FontSize.xs,
    fontWeight: '700',
  },
  rupeeDisplayContainer: {
    alignItems: 'center',
    justifyContent: 'center',
    paddingVertical: Spacing.xxl,
  },
  amountRow: {
    flexDirection: 'row',
    alignItems: 'flex-start',
    justifyContent: 'center',
  },
  currencySymbol: {
    fontSize: FontSize.xxl,
    fontWeight: '700',
    marginRight: 4,
    marginTop: 4,
  },
  amountValue: {
    fontSize: FontSize.hero,
    fontWeight: '800',
    letterSpacing: -1,
  },
  notePreview: {
    fontSize: FontSize.sm,
    marginTop: Spacing.xs,
    fontStyle: 'italic',
  },
  payBtnContainer: {
    marginTop: Spacing.sm,
  },
});
