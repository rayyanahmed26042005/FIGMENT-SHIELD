import React, {useState} from 'react';
import {
  View,
  Text,
  StyleSheet,
  ScrollView,
  Switch,
  TouchableOpacity,
  TextInput,
  Alert,
} from 'react-native';
import {useNavigation} from '@react-navigation/native';
import type {NativeStackNavigationProp} from '@react-navigation/native-stack';
import {useAppStore} from '../store';
import {Colors, Spacing, FontSize, Radius, Shadows} from '../theme';
import type {RootStackParamList} from '../types';
import {figmentApi} from '../api/client';
import {
  UserIcon,
  SettingsIcon,
  ShieldCheckIcon,
  LockIcon,
  FlaskIcon,
  ChevronRightIcon,
  RefreshCwIcon,
} from '../components/common/Icons';
import {Button} from '../components/common/Button';

type NavigationProp = NativeStackNavigationProp<RootStackParamList>;

export const ProfileScreen: React.FC = () => {
  const navigation = useNavigation<NavigationProp>();
  const {
    userId,
    userName,
    senderVpa,
    bank,
    theme,
    notificationsEnabled,
    trustedReceivers,
    backendUrl,
    backendOnline,
    healthData,
    toggleTheme,
    toggleNotifications,
    setBackendUrl,
    addTrustedReceiver,
    removeTrustedReceiver,
    clearAllData,
  } = useAppStore();

  const [newTrustedVpa, setNewTrustedVpa] = useState('');
  const [editingUrl, setEditingUrl] = useState(backendUrl);
  const [testingLatency, setTestingLatency] = useState(false);
  const [latencyResult, setLatencyResult] = useState<number | null>(null);

  const handleAddTrusted = () => {
    if (!newTrustedVpa.trim() || !newTrustedVpa.includes('@')) {
      Alert.alert('Invalid VPA', 'Please enter a valid UPI ID (e.g. friend@oksbi).');
      return;
    }
    addTrustedReceiver(newTrustedVpa.trim());
    setNewTrustedVpa('');
  };

  const handleTestConnection = async () => {
    setTestingLatency(true);
    const res = await figmentApi.checkConnection();
    setLatencyResult(res.latencyMs);
    setTestingLatency(false);
  };

  const handleSaveUrl = () => {
    setBackendUrl(editingUrl.trim());
    figmentApi.checkConnection();
    Alert.alert('Settings Saved', 'Backend API URL updated successfully.');
  };

  return (
    <View style={[styles.container, {backgroundColor: theme.colors.background}]}>
      {/* Header */}
      <View style={styles.header}>
        <Text style={[styles.title, {color: theme.colors.text}]}>Security & Settings</Text>
        <Text style={[styles.subtitle, {color: theme.colors.textSecondary}]}>
          FIGMENT Shield v2.0 Configuration
        </Text>
      </View>

      <ScrollView contentContainerStyle={styles.content} showsVerticalScrollIndicator={false}>
        {/* User Identity Card */}
        <View
          style={[
            styles.card,
            {backgroundColor: theme.colors.surface, borderColor: theme.colors.cardBorder},
          ]}>
          <View style={styles.userRow}>
            <View style={[styles.userAvatar, {backgroundColor: theme.colors.primarySurface}]}>
              <UserIcon size={26} color={theme.colors.primary} />
            </View>
            <View style={styles.userTextCol}>
              <Text style={[styles.userName, {color: theme.colors.text}]}>{userName}</Text>
              <Text style={[styles.userVpa, {color: theme.colors.textSecondary}]}>
                {senderVpa} • {bank}
              </Text>
              <Text style={[styles.userIdText, {color: theme.colors.textTertiary}]}>
                UUID: {userId.slice(0, 8)}...{userId.slice(-6)}
              </Text>
            </View>
          </View>
        </View>

        {/* Protection Preferences */}
        <Text style={[styles.sectionTitle, {color: theme.colors.textSecondary}]}>
          PREFERENCES & CONTROLS
        </Text>
        <View
          style={[
            styles.card,
            {backgroundColor: theme.colors.surface, borderColor: theme.colors.cardBorder},
          ]}>
          {/* Dark Theme Toggle */}
          <View style={styles.settingRow}>
            <View style={styles.settingTextCol}>
              <Text style={[styles.settingLabel, {color: theme.colors.text}]}>Dark Mode</Text>
              <Text style={[styles.settingSub, {color: theme.colors.textSecondary}]}>
                Modern sleek fintech dark aesthetic
              </Text>
            </View>
            <Switch
              value={theme.dark}
              onValueChange={toggleTheme}
              thumbColor={theme.dark ? Colors.primary : Colors.white}
              trackColor={{false: Colors.gray300, true: Colors.primaryLight}}
            />
          </View>

          <View style={[styles.divider, {backgroundColor: theme.colors.border}]} />

          {/* Local Notifications */}
          <View style={styles.settingRow}>
            <View style={styles.settingTextCol}>
              <Text style={[styles.settingLabel, {color: theme.colors.text}]}>
                Fraud Alert Notifications
              </Text>
              <Text style={[styles.settingSub, {color: theme.colors.textSecondary}]}>
                Instant notifications when high-risk payments are blocked
              </Text>
            </View>
            <Switch
              value={notificationsEnabled}
              onValueChange={toggleNotifications}
              thumbColor={notificationsEnabled ? Colors.primary : Colors.white}
              trackColor={{false: Colors.gray300, true: Colors.primaryLight}}
            />
          </View>

        </View>

        {/* Trusted Receivers Whitelist */}
        <Text style={[styles.sectionTitle, {color: theme.colors.textSecondary}]}>
          TRUSTED RECEIVERS WHITELIST
        </Text>
        <View
          style={[
            styles.card,
            {backgroundColor: theme.colors.surface, borderColor: theme.colors.cardBorder},
          ]}>
          <View style={styles.addTrustedRow}>
            <TextInput
              style={[
                styles.trustedInput,
                {
                  backgroundColor: theme.colors.surfaceVariant,
                  borderColor: theme.colors.border,
                  color: theme.colors.text,
                },
              ]}
              placeholder="Add UPI ID (e.g. friend@okhdfcbank)"
              placeholderTextColor={theme.colors.textTertiary}
              value={newTrustedVpa}
              onChangeText={setNewTrustedVpa}
              autoCapitalize="none"
            />
            <TouchableOpacity
              onPress={handleAddTrusted}
              style={[styles.addBtn, {backgroundColor: theme.colors.primary}]}>
              <Text style={styles.addBtnText}>Add</Text>
            </TouchableOpacity>
          </View>

          <View style={styles.trustedList}>
            {trustedReceivers.map((vpa, index) => (
              <View
                key={`trusted-${index}`}
                style={[
                  styles.trustedItem,
                  {backgroundColor: theme.colors.surfaceVariant},
                ]}>
                <Text style={[styles.trustedVpaText, {color: theme.colors.text}]}>
                  ✓ {vpa}
                </Text>
                <TouchableOpacity
                  onPress={() => removeTrustedReceiver(vpa)}
                  style={styles.removeBtn}>
                  <Text style={styles.removeBtnText}>Remove</Text>
                </TouchableOpacity>
              </View>
            ))}
          </View>
        </View>

        {/* Developer Mode & Backend Diagnostics */}
        <Text style={[styles.sectionTitle, {color: theme.colors.textSecondary}]}>
          DEVELOPER MODE & BACKEND DIAGNOSTICS
        </Text>
        <View
          style={[
            styles.card,
            {backgroundColor: theme.colors.surface, borderColor: theme.colors.cardBorder},
          ]}>
          <View style={styles.devHeader}>
            <Text style={[styles.devTitle, {color: theme.colors.text}]}>
              Backend Endpoint URL
            </Text>
            <View
              style={[
                styles.statusChip,
                {
                  backgroundColor: backendOnline
                    ? theme.colors.successLight
                    : theme.colors.warningLight,
                },
              ]}>
              <Text
                style={[
                  styles.statusChipText,
                  {color: backendOnline ? Colors.success : Colors.warning},
                ]}>
                {backendOnline ? 'CONNECTED' : 'OFFLINE'}
              </Text>
            </View>
          </View>

          <TextInput
            style={[
              styles.urlInput,
              {
                backgroundColor: theme.colors.surfaceVariant,
                borderColor: theme.colors.border,
                color: theme.colors.text,
              },
            ]}
            value={editingUrl}
            onChangeText={setEditingUrl}
            autoCapitalize="none"
            placeholder="http://10.0.2.2:8000"
          />

          <Text style={[styles.backendHint, {color: theme.colors.textSecondary}]}>
            Emulator: http://10.0.2.2:8000. Physical Android phone: use this computer’s Wi-Fi IP and port 8000 while both are on the same network.
          </Text>

          <View style={styles.devButtonsRow}>
            <Button
              title="Save URL"
              onPress={handleSaveUrl}
              variant="primary"
              size="sm"
              style={{flex: 1}}
            />
            <Button
              title="Ping Backend"
              onPress={handleTestConnection}
              loading={testingLatency}
              variant="secondary"
              size="sm"
              style={{flex: 1}}
            />
          </View>

          {latencyResult !== null && (
            <View style={styles.diagRow}>
              <Text style={[styles.diagLabel, {color: theme.colors.textSecondary}]}>
                Latency:
              </Text>
              <Text style={[styles.diagValue, {color: Colors.success}]}>
                {latencyResult} ms
              </Text>
            </View>
          )}

          {healthData && (
            <View style={styles.healthDetails}>
              <Text style={[styles.diagLabel, {color: theme.colors.textSecondary}]}>
                Backend Version: {healthData.version || '1.0.0'} ({healthData.behavior_model_version || 'heuristic'})
              </Text>
            </View>
          )}

          <TouchableOpacity
            onPress={() => navigation.navigate('Developer')}
            style={[styles.scenariosBtn, {backgroundColor: theme.colors.primarySurface}]}>
            <FlaskIcon size={18} color={theme.colors.primary} />
            <Text style={[styles.scenariosBtnText, {color: theme.colors.primary}]}>
              Open Buildathon Live Demo Test Suite
            </Text>
          </TouchableOpacity>
        </View>

        {/* Privacy Note */}
        <View style={styles.privacyCard}>
          <LockIcon size={16} color={Colors.gray500} />
          <Text style={[styles.privacyText, {color: theme.colors.textSecondary}]}>
            Privacy Guaranteed: FIGMENT Shield NEVER accesses your address book or contacts. All machine learning features are evaluated locally or pseudonymized.
          </Text>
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
    paddingHorizontal: Spacing.lg,
    paddingTop: Spacing.xl,
    paddingBottom: Spacing.sm,
  },
  title: {
    fontSize: FontSize.xxl,
    fontWeight: '800',
  },
  subtitle: {
    fontSize: FontSize.xs,
    marginTop: 2,
  },
  content: {
    padding: Spacing.lg,
    paddingBottom: Spacing.xxxl,
    gap: Spacing.md,
  },
  card: {
    borderRadius: Radius.xl,
    padding: Spacing.lg,
    borderWidth: 1,
    ...Shadows.sm,
  },
  userRow: {
    flexDirection: 'row',
    alignItems: 'center',
  },
  userAvatar: {
    width: 52,
    height: 52,
    borderRadius: Radius.full,
    alignItems: 'center',
    justifyContent: 'center',
    marginRight: Spacing.md,
  },
  userTextCol: {
    flex: 1,
  },
  userName: {
    fontSize: FontSize.md,
    fontWeight: '700',
  },
  userVpa: {
    fontSize: FontSize.xs,
    marginTop: 2,
  },
  userIdText: {
    fontSize: FontSize.xxs,
    marginTop: 2,
    fontFamily: 'monospace',
  },
  sectionTitle: {
    fontSize: FontSize.xxs,
    fontWeight: '700',
    letterSpacing: 1,
    marginTop: Spacing.sm,
  },
  settingRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    paddingVertical: Spacing.xs,
  },
  settingTextCol: {
    flex: 1,
    paddingRight: Spacing.md,
  },
  settingLabel: {
    fontSize: FontSize.sm,
    fontWeight: '600',
  },
  settingSub: {
    fontSize: FontSize.xxs,
    marginTop: 2,
    lineHeight: 14,
  },
  divider: {
    height: 1,
    marginVertical: Spacing.sm,
  },
  addTrustedRow: {
    flexDirection: 'row',
    gap: Spacing.sm,
    marginBottom: Spacing.md,
  },
  trustedInput: {
    flex: 1,
    height: 44,
    borderRadius: Radius.md,
    paddingHorizontal: Spacing.md,
    fontSize: FontSize.xs,
    borderWidth: 1,
  },
  addBtn: {
    paddingHorizontal: Spacing.lg,
    borderRadius: Radius.md,
    alignItems: 'center',
    justifyContent: 'center',
  },
  addBtnText: {
    color: Colors.white,
    fontSize: FontSize.xs,
    fontWeight: '700',
  },
  trustedList: {
    gap: Spacing.xs,
  },
  trustedItem: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    paddingHorizontal: Spacing.md,
    paddingVertical: Spacing.sm,
    borderRadius: Radius.md,
  },
  trustedVpaText: {
    fontSize: FontSize.xs,
    fontWeight: '600',
  },
  removeBtn: {
    paddingHorizontal: Spacing.sm,
    paddingVertical: 2,
  },
  removeBtnText: {
    color: Colors.danger,
    fontSize: FontSize.xxs,
    fontWeight: '700',
  },
  devHeader: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    marginBottom: Spacing.sm,
  },
  devTitle: {
    fontSize: FontSize.sm,
    fontWeight: '700',
  },
  statusChip: {
    paddingHorizontal: 8,
    paddingVertical: 2,
    borderRadius: Radius.xs,
  },
  statusChipText: {
    fontSize: FontSize.xxs,
    fontWeight: '800',
  },
  urlInput: {
    height: 44,
    borderRadius: Radius.md,
    paddingHorizontal: Spacing.md,
    fontSize: FontSize.xs,
    borderWidth: 1,
    marginBottom: Spacing.sm,
  },
  devButtonsRow: {
    flexDirection: 'row',
    gap: Spacing.sm,
  },
  backendHint: {
    fontSize: FontSize.xxs,
    lineHeight: 15,
    marginBottom: Spacing.sm,
  },
  diagRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    marginTop: Spacing.sm,
  },
  diagLabel: {
    fontSize: FontSize.xs,
  },
  diagValue: {
    fontSize: FontSize.xs,
    fontWeight: '700',
  },
  healthDetails: {
    marginTop: Spacing.xs,
  },
  scenariosBtn: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    padding: Spacing.md,
    borderRadius: Radius.lg,
    marginTop: Spacing.md,
    gap: Spacing.sm,
  },
  scenariosBtnText: {
    fontSize: FontSize.xs,
    fontWeight: '700',
  },
  privacyCard: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: Spacing.sm,
    paddingHorizontal: Spacing.sm,
    marginTop: Spacing.xs,
  },
  privacyText: {
    fontSize: FontSize.xxs,
    lineHeight: 16,
    flex: 1,
  },
});
