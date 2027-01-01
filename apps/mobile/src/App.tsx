import { fetch as nativeFetch } from "expo/fetch";
import * as SecureStore from "expo-secure-store";
import { useEffect, useRef, useState } from "react";
import type { ComponentRef, ReactNode } from "react";
import {
  ActivityIndicator, FlatList, Image, KeyboardAvoidingView, Linking, Platform, Pressable, ScrollView,
  StatusBar, StyleSheet, Text, TextInput, View,
} from "react-native";
import { SafeAreaProvider, SafeAreaView } from "react-native-safe-area-context";

import { ApiError, apiOrigin, createMobileApi } from "./api";
import type { Account, FeedCursor, MobileApi, Post, Profile } from "./api";

const storageKey = "nexud.mobile.session";
const secureStorage = {
  read: () => SecureStore.getItemAsync(storageKey),
  write: (value: string) => SecureStore.setItemAsync(storageKey, value, {
    keychainAccessible: SecureStore.WHEN_UNLOCKED_THIS_DEVICE_ONLY,
  }),
  clear: () => SecureStore.deleteItemAsync(storageKey),
};

function configuredApi() {
  const value = process.env.EXPO_PUBLIC_NEXUD_API_URL;
  if (!value) return null;
  try {
    const origin = apiOrigin(value.trim(), __DEV__);
    return { origin, api: createMobileApi(origin, nativeFetch, secureStorage) };
  } catch {
    return null;
  }
}

type Session = { kind: "checking" | "signed-out" | "unavailable" } | { kind: "active"; account: Account };
type Failure = (error: unknown, fallback: string) => string;

const colors = {
  navy: "#16324F", teal: "#126B82", aqua: "#DCEFF2", gold: "#D6A23A", paper: "#FFFDF8",
  background: "#F5F7F8", slate: "#536779", border: "#DFE7EB", danger: "#8B353A", white: "#FFFFFF",
};
const logo = require("../assets/nexud.png");
const serif = Platform.select({ ios: "Georgia", android: "serif", default: "serif" });
const formatDate = new Intl.DateTimeFormat("es-AR", { dateStyle: "medium" });

function userLabel(name: string | null, username: string | null) {
  return name?.trim() || (username ? `@${username}` : "Miembro de nexud");
}

function message(error: unknown, fallback: string) {
  return error instanceof ApiError ? error.message : fallback;
}

function Action({ children, onPress, disabled = false, secondary = false }: {
  children: string; onPress: () => void; disabled?: boolean; secondary?: boolean;
}) {
  return <Pressable accessibilityRole="button" accessibilityState={{ disabled }} disabled={disabled} onPress={onPress}
    style={({ pressed }) => [styles.action, secondary && styles.actionSecondary, (pressed || disabled) && styles.dimmed]}>
    <Text style={[styles.actionText, secondary && styles.actionTextSecondary]}>{children}</Text>
  </Pressable>;
}

function Notice({ text, onRetry }: { text: string; onRetry?: () => void }) {
  return <View style={styles.notice}>
    <Text accessibilityRole="alert" style={styles.body}>{text}</Text>
    {onRetry && <Action secondary onPress={onRetry}>Reintentar</Action>}
  </View>;
}

function Centered({ children }: { children: ReactNode }) {
  return <View style={styles.center}>{children}</View>;
}

function Brand() {
  return <View style={styles.brand}>
    <Image accessible={false} source={logo} style={styles.logo} />
    <Text style={styles.brandText}>nexud</Text>
  </View>;
}

function SignIn({ api, onSignedIn }: { api: MobileApi; onSignedIn: (account: Account) => void }) {
  const [identifier, setIdentifier] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const passwordInput = useRef<ComponentRef<typeof TextInput>>(null);
  const submitting = useRef(false);

  async function enter() {
    if (submitting.current || !identifier.trim() || !password) return;
    submitting.current = true;
    setBusy(true);
    setError("");
    try {
      const account = await api.signIn(identifier, password);
      setPassword("");
      onSignedIn(account);
    } catch (failure) {
      setError(message(failure, "No pudimos guardar la sesión en este dispositivo."));
    } finally {
      submitting.current = false;
      setBusy(false);
    }
  }

  return <KeyboardAvoidingView style={styles.fill} behavior={Platform.OS === "ios" ? "padding" : undefined}>
    <ScrollView contentContainerStyle={styles.signInLayout} keyboardShouldPersistTaps="handled">
      <View style={styles.welcome}>
        <Brand />
        <View style={styles.accent} />
        <Text accessibilityRole="header" style={styles.welcomeTitle}>Tu comunidad, más cerca.</Text>
      </View>
      <View style={styles.signInCard}>
        <Text accessibilityRole="header" style={styles.heading}>Iniciá sesión</Text>
        <Text style={styles.body}>Ingresá con tu cuenta de nexud.</Text>
        <Text style={styles.label}>Correo o nombre de usuario</Text>
        <TextInput accessibilityLabel="Correo o nombre de usuario" autoCapitalize="none" autoCorrect={false}
          autoComplete="username" value={identifier} onChangeText={setIdentifier} editable={!busy}
          placeholder="Tu correo o @usuario" placeholderTextColor={colors.slate} returnKeyType="next"
          onSubmitEditing={() => passwordInput.current?.focus()} maxLength={320} style={styles.input} />
        <Text style={styles.label}>Contraseña</Text>
        <TextInput ref={passwordInput} accessibilityLabel="Contraseña" autoComplete="current-password"
          secureTextEntry value={password} onChangeText={setPassword} editable={!busy} returnKeyType="go"
          onSubmitEditing={() => void enter()} maxLength={1024} style={styles.input} />
        {error ? <Notice text={error} /> : null}
        <Action onPress={() => void enter()} disabled={busy || !identifier.trim() || !password}>
          {busy ? "Ingresando…" : "Ingresar"}
        </Action>
      </View>
    </ScrollView>
  </KeyboardAvoidingView>;
}

function PostCard({ post }: { post: Post }) {
  const author = userLabel(post.author.display_name, post.author.username);
  return <View style={styles.card}>
    <View style={styles.postHeader}>
      <View style={styles.avatar}><Text style={styles.avatarText}>{author.replace(/^@/, "").slice(0, 1).toUpperCase()}</Text></View>
      <View style={styles.fill}>
        <Text style={styles.label}>{author}</Text>
        <Text style={styles.meta}>{formatDate.format(new Date(post.created_at))}</Text>
      </View>
    </View>
    {post.scripture && <View style={styles.scripture}>
      <Text style={styles.label}>
        {post.scripture.book} {post.scripture.chapter}:{post.scripture.verse_start}
        {post.scripture.verse_end != null ? `–${post.scripture.verse_end}` : ""}
      </Text>
    </View>}
    {post.body ? <Text style={styles.postBody}>{post.body}</Text> : null}
    {post.images.length > 0 && <Text style={styles.meta}>
      {post.images.length === 1 ? "1 foto disponible en la web" : `${post.images.length} fotos disponibles en la web`}
    </Text>}
    <Text style={styles.meta}>{post.reaction_count} Me gusta · {post.comment_count} comentarios</Text>
  </View>;
}

function Feed({ api, onFailure }: { api: MobileApi; onFailure: Failure }) {
  const [items, setItems] = useState<Post[]>([]);
  const [cursor, setCursor] = useState<FeedCursor | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const pending = useRef<AbortController | null>(null);
  const failedPage = useRef<FeedCursor | undefined>(undefined);

  async function load(next?: FeedCursor) {
    if (pending.current) return;
    const controller = new AbortController();
    pending.current = controller;
    setLoading(true);
    setError("");
    try {
      const page = await api.feed(next, controller.signal);
      if (controller.signal.aborted) return;
      setItems((current) => {
        if (!next) return page.items;
        const existing = new Set(current.map((post) => post.id));
        return [...current, ...page.items.filter((post) => !existing.has(post.id))];
      });
      setCursor(page.next_cursor);
    } catch (failure) {
      if (!controller.signal.aborted) {
        failedPage.current = next;
        setError(onFailure(failure, "No pudimos cargar Inicio."));
      }
    } finally {
      if (pending.current === controller) {
        pending.current = null;
        if (!controller.signal.aborted) setLoading(false);
      }
    }
  }

  useEffect(() => {
    void load();
    return () => {
      pending.current?.abort();
      pending.current = null;
    };
  }, []);

  return <FlatList data={items} keyExtractor={(post) => post.id} renderItem={({ item }) => <PostCard post={item} />}
    contentContainerStyle={styles.content} refreshing={loading && items.length > 0}
    onRefresh={() => void load()}
    ListHeaderComponent={<View style={styles.pageTitle}>
      <Text accessibilityRole="header" style={styles.heading}>Inicio</Text>
      <View style={styles.accent} />
      <Text style={styles.body}>Publicaciones de miembros de nexud.</Text>
    </View>}
    ListEmptyComponent={loading ? <ActivityIndicator color={colors.teal} /> : !error ?
      <Notice text="Todavía no hay publicaciones para mostrar." /> : undefined}
    ListFooterComponent={error ? <Notice text={error} onRetry={() => void load(failedPage.current)} /> :
      cursor ? <Action secondary disabled={loading} onPress={() => void load(cursor)}>Ver más publicaciones</Action> : undefined}
  />;
}

function ProfileScreen({ account, api, onFailure, onSignOut, setupOrigin }: {
  account: Account; api: MobileApi; onFailure: Failure; onSignOut: () => void; setupOrigin?: string;
}) {
  const [profile, setProfile] = useState<Profile>();
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);
  const [signingOut, setSigningOut] = useState(false);

  useEffect(() => {
    if (setupOrigin) return;
    const controller = new AbortController();
    void api.profile(controller.signal).then((data) => {
      if (!controller.signal.aborted) setProfile(data);
    }).catch((failure: unknown) => {
      if (!controller.signal.aborted) setError(onFailure(failure, "No pudimos cargar tu perfil."));
    });
    return () => controller.abort();
  }, [api, attempt, setupOrigin]);

  async function signOut() {
    setSigningOut(true);
    setError("");
    try {
      await api.signOut();
      onSignOut();
    } catch (failure) {
      setError(onFailure(failure, "No pudimos cerrar sesión."));
    } finally {
      setSigningOut(false);
    }
  }

  return <ScrollView contentContainerStyle={styles.content}>
    <View style={styles.pageTitle}>
      <Text accessibilityRole="header" style={styles.heading}>Mi perfil</Text>
      <View style={styles.accent} />
    </View>
    {setupOrigin ? <>
      <Notice text="Completá tu nombre de usuario en la web de nexud. Después, volvé a iniciar sesión en la app." />
      <Action onPress={() => void Linking.openURL(setupOrigin).catch(() => setError("No pudimos abrir la web."))}>
        Abrir nexud en la web
      </Action>
    </> : !profile && !error && <ActivityIndicator color={colors.teal} />}
    {profile && <View style={styles.card}>
      <Text style={styles.label}>{userLabel(profile.display_name, profile.username)}</Text>
      {profile.display_name && profile.username && <Text style={styles.meta}>@{profile.username}</Text>}
      <Text style={styles.meta}>{account.email}</Text>
      <Text style={styles.postBody}>{profile.bio || "Todavía no tenés una biografía."}</Text>
    </View>}
    {error ? <Notice text={error} onRetry={profile || setupOrigin ? undefined : () => { setError(""); setAttempt((value) => value + 1); }} /> : null}
    <Action secondary disabled={signingOut} onPress={() => void signOut()}>{signingOut ? "Cerrando…" : "Cerrar sesión"}</Action>
  </ScrollView>;
}

function Workspace({ account, api, origin, onSignOut }: {
  account: Account; api: MobileApi; origin: string; onSignOut: () => void;
}) {
  const [tab, setTab] = useState<"home" | "profile">("home");
  const onFailure: Failure = (error, fallback) => {
    if (error instanceof ApiError && error.status === 401) onSignOut();
    return message(error, fallback);
  };

  return <View style={styles.fill}>
    <View style={styles.topbar}><Brand /></View>
    {!account.username ?
      <ProfileScreen account={account} api={api} onFailure={onFailure} onSignOut={onSignOut} setupOrigin={origin} /> : <>
      {tab === "home" ? <Feed api={api} onFailure={onFailure} /> :
        <ProfileScreen account={account} api={api} onFailure={onFailure} onSignOut={onSignOut} />}
      <View style={styles.tabs}>
        <Pressable accessibilityRole="tab" accessibilityState={{ selected: tab === "home" }}
          style={[styles.tab, tab === "home" && styles.tabSelected]} onPress={() => setTab("home")}>
          <Text style={styles.tabText}>Inicio</Text>
        </Pressable>
        <Pressable accessibilityRole="tab" accessibilityState={{ selected: tab === "profile" }}
          style={[styles.tab, tab === "profile" && styles.tabSelected]} onPress={() => setTab("profile")}>
          <Text style={styles.tabText}>Mi perfil</Text>
        </Pressable>
      </View>
    </>}
  </View>;
}

export default function App() {
  const [configuration] = useState(configuredApi);
  const [session, setSession] = useState<Session>({ kind: "checking" });
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    if (!configuration) return;
    const controller = new AbortController();
    void configuration.api.restore(controller.signal).then((account) => {
      if (!controller.signal.aborted) setSession(account ? { kind: "active", account } : { kind: "signed-out" });
    }).catch(() => {
      if (!controller.signal.aborted) setSession({ kind: "unavailable" });
    });
    return () => controller.abort();
  }, [configuration, attempt]);

  return <SafeAreaProvider>
    <SafeAreaView style={styles.root}>
      <StatusBar barStyle="dark-content" />
      {!configuration ? <Centered><Brand /><Notice text="Falta configurar la dirección de nexud para esta instalación." /></Centered> :
        session.kind === "active" ? <Workspace account={session.account} {...configuration} onSignOut={() => setSession({ kind: "signed-out" })} /> :
        session.kind === "signed-out" ? <SignIn api={configuration.api} onSignedIn={(account) => setSession({ kind: "active", account })} /> :
        session.kind === "unavailable" ? <Centered><Notice text="No pudimos comprobar tu sesión." onRetry={() => {
          setSession({ kind: "checking" });
          setAttempt((value) => value + 1);
        }} /></Centered> :
        <Centered><Brand /><ActivityIndicator color={colors.teal} /><Text accessibilityRole="progressbar" style={styles.body}>Comprobando sesión…</Text></Centered>}
    </SafeAreaView>
  </SafeAreaProvider>;
}

const styles = StyleSheet.create({
  root: { flex: 1, backgroundColor: colors.background },
  fill: { flex: 1 },
  center: { flex: 1, justifyContent: "center", gap: 16, padding: 24, maxWidth: 560, width: "100%", alignSelf: "center" },
  brand: { flexDirection: "row", alignItems: "center", gap: 10 },
  logo: { width: 38, height: 38, borderRadius: 11 },
  brandText: { color: colors.navy, fontSize: 23, fontWeight: "800", letterSpacing: -0.7 },
  welcome: { padding: 24, gap: 14, backgroundColor: colors.aqua, borderRadius: 24 },
  welcomeTitle: { color: colors.navy, fontFamily: serif, fontSize: 37, letterSpacing: -1.3 },
  accent: { width: 29, height: 3, borderRadius: 2, backgroundColor: colors.gold },
  heading: { color: colors.navy, fontFamily: serif, fontSize: 31, letterSpacing: -0.8 },
  body: { color: colors.slate, fontSize: 15, lineHeight: 21 },
  label: { color: colors.navy, fontSize: 15, fontWeight: "700" },
  meta: { color: colors.slate, fontSize: 13, lineHeight: 18 },
  topbar: { paddingHorizontal: 20, paddingVertical: 9, backgroundColor: colors.paper, borderBottomWidth: 1, borderColor: colors.border },
  signInLayout: { flexGrow: 1, justifyContent: "center", gap: 16, padding: 18, maxWidth: 540, width: "100%", alignSelf: "center" },
  signInCard: { padding: 20, gap: 12, backgroundColor: colors.paper, borderRadius: 22, borderWidth: 1, borderColor: colors.border },
  input: { minHeight: 48, borderWidth: 1, borderColor: colors.slate, borderRadius: 10, paddingHorizontal: 12, color: colors.navy, backgroundColor: colors.white, fontSize: 16 },
  action: { minHeight: 46, alignItems: "center", justifyContent: "center", borderRadius: 12, borderWidth: 1, borderColor: colors.teal, backgroundColor: colors.teal, paddingHorizontal: 16, paddingVertical: 10 },
  actionSecondary: { backgroundColor: colors.paper },
  actionText: { color: colors.white, fontSize: 15, fontWeight: "700", textAlign: "center" },
  actionTextSecondary: { color: colors.teal },
  dimmed: { opacity: 0.65 },
  content: { padding: 16, paddingBottom: 24, gap: 12, maxWidth: 680, width: "100%", alignSelf: "center" },
  pageTitle: { gap: 8, paddingBottom: 7, paddingTop: 6 },
  card: { gap: 9, padding: 15, backgroundColor: colors.paper, borderRadius: 16, borderWidth: 1, borderColor: colors.border },
  postHeader: { flexDirection: "row", alignItems: "center", gap: 11 },
  avatar: { width: 42, height: 42, alignItems: "center", justifyContent: "center", backgroundColor: colors.aqua, borderRadius: 24 },
  avatarText: { color: colors.teal, fontWeight: "700", fontSize: 17 },
  postBody: { color: colors.navy, fontSize: 16, lineHeight: 23 },
  scripture: { backgroundColor: colors.aqua, borderRadius: 8, padding: 10, borderLeftWidth: 3, borderLeftColor: colors.gold },
  notice: { borderColor: colors.border, backgroundColor: colors.paper, borderWidth: 1, borderRadius: 12, padding: 12, gap: 9 },
  tabs: { flexDirection: "row", backgroundColor: colors.navy, gap: 8, padding: 8, paddingHorizontal: 16 },
  tab: { flex: 1, minHeight: 46, justifyContent: "center", alignItems: "center", padding: 8, borderRadius: 10 },
  tabSelected: { backgroundColor: colors.teal },
  tabText: { color: colors.white, fontWeight: "700", fontSize: 15, textAlign: "center" },
});
