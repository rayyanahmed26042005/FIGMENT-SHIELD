import React, {useEffect, useState} from 'react';
import {
  View,
  Text,
  Modal,
  StyleSheet,
  TouchableOpacity,
  TouchableWithoutFeedback,
  ScrollView,
  ActivityIndicator,
  Alert,
} from 'react-native';
import {useAppStore} from '../../store';
import {Colors, Spacing, FontSize, Radius, Shadows} from '../../theme';
import type {UpiApp, PaymentSession} from '../../types';
import {getInstalledUpiApps, launchUpiApp} from '../../native/NativeModules';
import {formatINR} from '../../utils/formatters';
import {LockIcon, CheckCircleIcon, ZapIcon} from '../common/Icons';

interface UpiAppBottomSheetProps {
  visible: boolean;
  session: PaymentSession;
  onClose: () => void;
  onAppLaunched?: (app: UpiApp) => void;
}

export const UpiAppBottomSheet: React.FC<UpiAppBottomSheetProps> = ({
  visible,
  session,
  onClose,
  onAppLaunched,
}) => {
  const {theme} = useAppStore();
  const [apps, setApps] = useState<UpiApp[]>([]);
  const [loading, setLoading] = useState(true);
  const [launchingApp, setLaunchingApp] = useState<string | null>(null);

  useEffect(() => {
    if (visible) {
      loadApps();
    }
  }, [visible]);

  const loadApps = async () => {
    setLoading(true);
    try {
      const installed = await getInstalledUpiApps();
      setApps(installed);
    } catch {
      // Fallback
    } finally {
      setLoading(false);
    }
  };

  const handleSelectApp = async (app: UpiApp) => {
    setLaunchingApp(app.packageName);
    try {
      const launched = await launchUpiApp(
        app.packageName,
        session.receiverVpa,
        session.receiverName || session.merchantName || 'Receiver',
        session.amount.toString(),
        session.note || 'Payment',
      );
      if (!launched) {
        throw new Error('UPI app could not be opened');
      }
      if (onAppLaunched) {
        onAppLaunched(app);
      }
      onClose();
    } catch {
      Alert.alert(
        'Unable to open payment app',
        `${app.name} could not be opened. Make sure it is installed and has an active UPI account, then try again.`,
      );
    } finally {
      setLaunchingApp(null);
    }
  };

  const getAppColor = (name: string) => {
    const n = name.toLowerCase();
    if (n.includes('google')) return '#4285F4';
    if (n.includes('phonepe')) return '#5F259F';
    if (n.includes('paytm')) return '#00BAF2';
    if (n.includes('bhim')) return '#00796B';
    if (n.includes('amazon')) return '#FF9900';
    if (n.includes('cred')) return '#1B1B1B';
    return Colors.primary;
  };

  return (
    <Modal
      visible={visible}
      transparent
      animationType="slide"
      onRequestClose={onClose}>
      <TouchableWithoutFeedback onPress={onClose}>
        <View style={[styles.overlay, {backgroundColor: theme.colors.overlay}]}>
          <TouchableWithoutFeedback>
            <View
              style={[
                styles.sheetContainer,
                {backgroundColor: theme.colors.surface},
              ]}>
              {/* Drag Handle */}
              <View style={styles.handle} />

              {/* Header */}
              <View style={styles.header}>
                <View style={styles.titleRow}>
                  <LockIcon size={20} color={Colors.success} />
                  <Text style={[styles.title, {color: theme.colors.text}]}>
                    FIGMENT Verified: Choose UPI App
                  </Text>
                </View>
                <Text style={[styles.subtitle, {color: theme.colors.textSecondary}]}>
                  Select an authorized banking app to complete {formatINR(session.amount)}
                </Text>
              </View>

              {/* Amount Preview Card */}
              <View
                style={[
                  styles.previewCard,
                  {backgroundColor: theme.dark ? Colors.gray800 : Colors.gray50},
                ]}>
                <View>
                  <Text style={[styles.payToLabel, {color: theme.colors.textSecondary}]}>
                    Paying to
                  </Text>
                  <Text style={[styles.payToName, {color: theme.colors.text}]}>
                    {session.receiverName || session.merchantName || session.receiverVpa}
                  </Text>
                  <Text style={[styles.payToVpa, {color: theme.colors.textSecondary}]}>
                    {session.receiverVpa}
                  </Text>
                </View>
                <Text style={[styles.amountText, {color: theme.colors.primary}]}>
                  {formatINR(session.amount)}
                </Text>
              </View>

              {/* Apps List */}
              <Text style={[styles.sectionTitle, {color: theme.colors.textSecondary}]}>
                INSTALLED UPI APPS
              </Text>

              {loading ? (
                <View style={styles.loadingContainer}>
                  <ActivityIndicator color={Colors.primary} />
                </View>
              ) : (
                <ScrollView style={styles.appsList} showsVerticalScrollIndicator={false}>
                  {apps.map(app => {
                    const brandColor = getAppColor(app.name);
                    const isLaunching = launchingApp === app.packageName;

                    return (
                      <TouchableOpacity
                        key={app.packageName}
                        activeOpacity={0.7}
                        onPress={() => handleSelectApp(app)}
                        disabled={isLaunching}
                        style={[
                          styles.appItem,
                          {
                            backgroundColor: theme.dark ? Colors.gray800 : Colors.white,
                            borderColor: theme.dark ? Colors.gray700 : Colors.gray200,
                          },
                        ]}>
                        <View style={styles.appLeft}>
                          <View
                            style={[
                              styles.appLogoBox,
                              {backgroundColor: brandColor + '15', borderColor: brandColor},
                            ]}>
                            <Text style={[styles.appLogoText, {color: brandColor}]}>
                              {app.name.charAt(0)}
                            </Text>
                          </View>
                          <View>
                            <Text style={[styles.appName, {color: theme.colors.text}]}>
                              {app.name}
                            </Text>
                            <Text style={[styles.appStatus, {color: theme.colors.textSecondary}]}>
                              Official UPI Provider
                            </Text>
                          </View>
                        </View>

                        {isLaunching ? (
                          <ActivityIndicator size="small" color={brandColor} />
                        ) : (
                          <View style={[styles.openChip, {backgroundColor: brandColor + '15'}]}>
                            <Text style={[styles.openChipText, {color: brandColor}]}>
                              Open
                            </Text>
                          </View>
                        )}
                      </TouchableOpacity>
                    );
                  })}
                </ScrollView>
              )}

              {/* Safety Footnote */}
              <View style={styles.footerNote}>
                <CheckCircleIcon size={14} color={Colors.success} />
                <Text style={[styles.footerText, {color: theme.colors.textSecondary}]}>
                  FIGMENT never processes payments directly. Secured by 256-bit encryption.
                </Text>
              </View>
            </View>
          </TouchableWithoutFeedback>
        </View>
      </TouchableWithoutFeedback>
    </Modal>
  );
};

const styles = StyleSheet.create({
  overlay: {
    flex: 1,
    justifyContent: 'flex-end',
  },
  sheetContainer: {
    borderTopLeftRadius: Radius.xxl,
    borderTopRightRadius: Radius.xxl,
    paddingHorizontal: Spacing.xl,
    paddingTop: Spacing.md,
    paddingBottom: Spacing.xxxl,
    maxHeight: '80%',
    ...Shadows.lg,
  },
  handle: {
    width: 40,
    height: 4,
    backgroundColor: Colors.gray400,
    borderRadius: Radius.full,
    alignSelf: 'center',
    marginBottom: Spacing.md,
  },
  header: {
    marginBottom: Spacing.md,
  },
  titleRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: Spacing.sm,
  },
  title: {
    fontSize: FontSize.lg,
    fontWeight: '700',
  },
  subtitle: {
    fontSize: FontSize.xs,
    marginTop: 4,
  },
  previewCard: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    padding: Spacing.md,
    borderRadius: Radius.lg,
    marginBottom: Spacing.lg,
  },
  payToLabel: {
    fontSize: FontSize.xxs,
    textTransform: 'uppercase',
    fontWeight: '600',
  },
  payToName: {
    fontSize: FontSize.sm,
    fontWeight: '700',
    marginTop: 1,
  },
  payToVpa: {
    fontSize: FontSize.xs,
  },
  amountText: {
    fontSize: FontSize.xl,
    fontWeight: '800',
  },
  sectionTitle: {
    fontSize: FontSize.xxs,
    fontWeight: '700',
    letterSpacing: 1,
    marginBottom: Spacing.sm,
  },
  loadingContainer: {
    padding: Spacing.xxl,
    alignItems: 'center',
  },
  appsList: {
    maxHeight: 240,
  },
  appItem: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    padding: Spacing.md,
    borderRadius: Radius.lg,
    borderWidth: 1,
    marginBottom: Spacing.sm,
  },
  appLeft: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: Spacing.md,
  },
  appLogoBox: {
    width: 40,
    height: 40,
    borderRadius: Radius.md,
    borderWidth: 1.5,
    alignItems: 'center',
    justifyContent: 'center',
  },
  appLogoText: {
    fontSize: FontSize.lg,
    fontWeight: '800',
  },
  appName: {
    fontSize: FontSize.sm,
    fontWeight: '700',
  },
  appStatus: {
    fontSize: FontSize.xxs,
    marginTop: 1,
  },
  openChip: {
    paddingHorizontal: Spacing.md,
    paddingVertical: Spacing.xs,
    borderRadius: Radius.full,
  },
  openChipText: {
    fontSize: FontSize.xs,
    fontWeight: '700',
  },
  footerNote: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: Spacing.xs,
    marginTop: Spacing.md,
    justifyContent: 'center',
  },
  footerText: {
    fontSize: FontSize.xxs,
  },
});
