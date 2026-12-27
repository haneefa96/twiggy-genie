import React, { useEffect, useMemo, useRef, useState } from "react";
import { api, getToken, setToken } from "./api";
import { formatPaise, formatRupees } from "./format";

const TABS = [
  { id: "discover", label: "Discover" },
  { id: "genie", label: "Genie" },
  { id: "orders", label: "Orders" },
  { id: "group", label: "Group" },
  { id: "profile", label: "Profile" },
];

function getInitialTab() {
  const path = window.location.pathname.replace("/", "");
  return TABS.some((tab) => tab.id === path) ? path : "discover";
}

function displayErrorMessage(message) {
  return message === "Invalid or expired token"
    ? "Please sign in again to continue."
    : message;
}

function AuthScreen({ onAuthenticated, notice }) {
  const [mode, setMode] = useState("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(event) {
    event.preventDefault();
    setError("");
    setBusy(true);
    try {
      if (mode === "signup") await api.signup(email, password);
      const result = await api.login(email, password);
      setToken(result.token);
      onAuthenticated();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="auth-shell">
      <section className="auth-panel">
        <p className="eyebrow">Twiggy Genie</p>
        <h1>{mode === "login" ? "Sign in" : "Create account"}</h1>
        <div className="segmented" aria-label="Authentication mode">
          <button className={mode === "login" ? "active" : ""} onClick={() => setMode("login")} type="button">Sign in</button>
          <button className={mode === "signup" ? "active" : ""} onClick={() => setMode("signup")} type="button">Sign up</button>
        </div>
        <form onSubmit={submit}>
          <label>Email<input type="email" value={email} onChange={(event) => setEmail(event.target.value)} required /></label>
          <label>Password<input type="password" minLength={8} value={password} onChange={(event) => setPassword(event.target.value)} required /></label>
          {(error || notice) && <p className="error" role="alert">{displayErrorMessage(error || notice)}</p>}
          <button className="primary full" disabled={busy} type="submit">
            {busy ? "Please wait..." : mode === "login" ? "Sign in" : "Create account"}
          </button>
        </form>
      </section>
    </main>
  );
}

function CartControls({ quantity, onMinus, onPlus, busy }) {
  if (!quantity) return null;
  return (
    <div className="quantity-control" aria-label={`Quantity ${quantity}`}>
      <button type="button" onClick={onMinus} disabled={busy || quantity <= 1} aria-label="Decrease quantity">−</button>
      <span>{quantity}</span>
      <button type="button" onClick={onPlus} disabled={busy} aria-label="Increase quantity">+</button>
    </div>
  );
}

export default function App() {
  const [authenticated, setAuthenticated] = useState(Boolean(getToken()));
  const [sessionChecking, setSessionChecking] = useState(Boolean(getToken()));
  const [authNotice, setAuthNotice] = useState("");
  const [logoutBusy, setLogoutBusy] = useState(false);
  const [tab, setTab] = useState(getInitialTab);
  const [profile, setProfile] = useState(null);
  const [cart, setCart] = useState(null);
  const [cartId, setCartId] = useState(localStorage.getItem("twiggy_cart_id") || "");
  const [restaurants, setRestaurants] = useState([]);
  const [selectedRestaurant, setSelectedRestaurant] = useState(null);
  const [menu, setMenu] = useState(null);
  const [orders, setOrders] = useState([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [cartOpen, setCartOpen] = useState(false);
  const [search, setSearch] = useState({ city: "", diet: "", maxPrice: "", cuisine: "", minRating: "" });
  const [preview, setPreview] = useState(null);
  const [highValueAcknowledged, setHighValueAcknowledged] = useState(false);
  const [checkoutIdempotencyKey, setCheckoutIdempotencyKey] = useState("");
  const [checkoutBusy, setCheckoutBusy] = useState(false);
  const [checkoutError, setCheckoutError] = useState("");
  const [confirmedOrder, setConfirmedOrder] = useState(null);
  const [genieMessages, setGenieMessages] = useState([]);
  const [genieConversationId, setGenieConversationId] = useState("");
  const [genieInput, setGenieInput] = useState("");
  const [genieBusy, setGenieBusy] = useState(false);
  const [preferenceMemory, setPreferenceMemory] = useState([]);
  const [recording, setRecording] = useState(false);
  const [voiceBusy, setVoiceBusy] = useState(false);
  const [voiceError, setVoiceError] = useState("");
  const [voicePlaying, setVoicePlaying] = useState(false);
  const [groupOrder, setGroupOrder] = useState(null);
  const [groupInviteToken, setGroupInviteToken] = useState("");
  const [weatherContext, setWeatherContext] = useState(null);
  const mediaRecorderRef = useRef(null);
  const voiceChunksRef = useRef([]);
  const voiceAudioRef = useRef(null);
  const checkoutLock = useRef(false);

  function clearSession(notice = "") {
    setToken("");
    localStorage.removeItem("twiggy_cart_id");
    setCartId("");
    setCart(null);
    setProfile(null);
    setRestaurants([]);
    setSelectedRestaurant(null);
    setMenu(null);
    setOrders([]);
    setPreview(null);
    setHighValueAcknowledged(false);
    setCheckoutIdempotencyKey("");
    setConfirmedOrder(null);
    setGenieMessages([]);
    setGenieConversationId("");
    setPreferenceMemory([]);
    setGroupOrder(null);
    setCartOpen(false);
    setError("");
    setAuthNotice(notice);
    setAuthenticated(false);
    setSessionChecking(false);
    setLoading(false);
    setTab("discover");
    window.history.replaceState({}, "", "/");
  }

  async function signOut() {
    setLogoutBusy(true);
    let notice = "";
    try {
      await api.logout();
    } catch (err) {
      notice = err.message;
    } finally {
      clearSession(notice);
      setLogoutBusy(false);
    }
  }

  useEffect(() => {
    function handleUnauthorized() {
      clearSession("Your session has expired. Please sign in again.");
    }
    window.addEventListener("twiggy:unauthorized", handleUnauthorized);
    return () => window.removeEventListener("twiggy:unauthorized", handleUnauthorized);
  }, []);

  async function initialize() {
    setLoading(true);
    setError("");
    let profileVerified = false;
    try {
      const profileData = await api.getProfile();
      profileVerified = true;
      setSessionChecking(false);
      setAuthNotice("");
      setProfile(profileData);
      setSearch((current) => ({
        ...current,
        city: profileData.city || "Mumbai",
        diet: profileData.diet || "",
      }));
      if (typeof api.getPreferenceMemory === "function") {
        try {
          const memory = await api.getPreferenceMemory();
          setPreferenceMemory(memory.memory || []);
        } catch {
          setPreferenceMemory([]);
        }
      }

      let activeCartId = cartId;
      if (!activeCartId) {
        const created = await api.createCart();
        activeCartId = created.id;
        localStorage.setItem("twiggy_cart_id", activeCartId);
        setCartId(activeCartId);
      }
      const cartData = await api.getCart(activeCartId).catch(async () => {
        const created = await api.createCart();
        localStorage.setItem("twiggy_cart_id", created.id);
        setCartId(created.id);
        return api.getCart(created.id);
      });
      setCart(cartData);

      const city = profileData.city || "Mumbai";
      const results = await api.searchRestaurants({ city, diet: profileData.diet, max_price_band: "" });
      setRestaurants(results.restaurants || []);
    } catch (err) {
      setError(err.message);
      if (!profileVerified) {
        setSessionChecking(false);
        setAuthenticated(false);
        setAuthNotice(err.message);
      }
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    if (authenticated) initialize();
  }, [authenticated]);

  useEffect(() => {
    function onPopState() {
      setTab(getInitialTab());
    }
    window.addEventListener("popstate", onPopState);
    return () => window.removeEventListener("popstate", onPopState);
  }, []);

  function navigate(nextTab) {
    setTab(nextTab);
    window.history.pushState({}, "", `/${nextTab}`);
  }

  async function runSearch(event) {
    event?.preventDefault();
    setLoading(true);
    setError("");
    try {
      const results = await api.searchRestaurants({
        city: search.city,
        diet: search.diet,
        max_price_band: search.maxPrice,
        cuisine: search.cuisine,
        min_rating: search.minRating,
      });
      setRestaurants(results.restaurants || []);
      setSelectedRestaurant(null);
      setMenu(null);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  async function openRestaurant(restaurant) {
    setSelectedRestaurant(restaurant);
    setLoading(true);
    setError("");
    try {
      setMenu(await api.getMenu(restaurant.id));
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  async function refreshCart() {
    if (!cartId) return;
    setPreview(null);
    setHighValueAcknowledged(false);
    setCheckoutIdempotencyKey("");
    setCheckoutError("");
    setCart(await api.getCart(cartId));
  }

  async function addDish(dish) {
    setLoading(true);
    setError("");
    try {
      await api.addCartItem(cartId, dish.id, 1);
      await refreshCart();
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  async function changeQuantity(item, quantity) {
    setLoading(true);
    setError("");
    try {
      if (quantity < 1) await api.removeCartItem(cartId, item.item_id);
      else await api.updateCartItem(cartId, item.item_id, quantity);
      await refreshCart();
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  async function removeItem(item) {
    setLoading(true);
    setError("");
    try {
      await api.removeCartItem(cartId, item.item_id);
      await refreshCart();
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  async function loadOrders() {
    setLoading(true);
    setError("");
    try {
      setOrders(await api.listOrders());
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    if (authenticated && tab === "orders") loadOrders();
  }, [tab, authenticated]);

  async function previewCheckout() {
    setCheckoutBusy(true);
    setCheckoutError("");
    setPreview(null);
    setCheckoutIdempotencyKey("");
    try {
      const result = await api.previewOrder(cartId);
      setPreview(result);
      setHighValueAcknowledged(false);
      setCheckoutIdempotencyKey(crypto.randomUUID());
    } catch (err) {
      setCheckoutError(err.message);
    } finally {
      setCheckoutBusy(false);
    }
  }

  async function approveAndPlace() {
    if (!preview?.id || checkoutLock.current) return;
    checkoutLock.current = true;
    setCheckoutBusy(true);
    setCheckoutError("");
    try {
      if (!preview.can_proceed) throw new Error("Preview has policy validation errors.");
      if (preview.requires_approval && !highValueAcknowledged) {
        throw new Error("Please acknowledge the high-value order total before continuing.");
      }
      const pending = await api.placePendingOrder(preview.id, checkoutIdempotencyKey);
      let current = await api.getOrder(pending.id);
      if (!current.approved_by_user) {
        current = await api.approveOrder(
          current.id,
          preview.requires_approval ? preview.total_paise : undefined,
        );
      }
      const placed = current.placed_at ? current : await api.placeApprovedOrder(current.id);
      setConfirmedOrder(placed);
      if (typeof api.streamOrder === "function") {
        api.streamOrder(placed.id, (eventData) => {
          if (eventData.type === "status" && eventData.order) {
            setConfirmedOrder(eventData.order);
          }
        }).catch(() => {});
      }
      setPreview(null);
      setCheckoutIdempotencyKey("");
      setCartOpen(false);
      await refreshCart();
      await loadOrders();
    } catch (err) {
      setCheckoutError(err.message);
    } finally {
      checkoutLock.current = false;
      setCheckoutBusy(false);
    }
  }

  async function cancelOrder(orderId) {
    setLoading(true);
    setError("");
    try {
      await api.cancelOrder(orderId);
      await loadOrders();
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  async function loadWeatherContext() {
    if (!profile?.city) return;
    setLoading(true);
    setError("");
    try {
      setWeatherContext(await api.getWeatherRecommendations(profile.city));
    } catch (err) {
      setWeatherContext({ available: false, reason: err.message });
    } finally {
      setLoading(false);
    }
  }

  async function startVoiceRecording() {
    setVoiceError("");
    if (!navigator.mediaDevices?.getUserMedia || !window.MediaRecorder) {
      setVoiceError("Voice recording is not supported by this browser.");
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const recorder = new MediaRecorder(stream, {
        mimeType: MediaRecorder.isTypeSupported("audio/webm;codecs=opus")
          ? "audio/webm;codecs=opus"
          : "audio/webm",
      });
      voiceChunksRef.current = [];
      recorder.ondataavailable = (event) => {
        if (event.data.size) voiceChunksRef.current.push(event.data);
      };
      recorder.onstop = async () => {
        stream.getTracks().forEach((track) => track.stop());
        const blob = new Blob(voiceChunksRef.current, { type: recorder.mimeType });
        if (!blob.size) {
          setVoiceError("The voice recording was empty.");
          return;
        }
        const formData = new FormData();
        formData.append("file", blob, "voice.webm");
        formData.append("mode", "codemix");
        setVoiceBusy(true);
        try {
          const result = await api.transcribeVoice(formData);
          setGenieInput(result.transcript || "");
        } catch (err) {
          setVoiceError(err.message);
        } finally {
          setVoiceBusy(false);
        }
      };
      mediaRecorderRef.current = recorder;
      recorder.start();
      setRecording(true);
    } catch (err) {
      setVoiceError(err.message);
    }
  }

  function stopVoiceRecording() {
    const recorder = mediaRecorderRef.current;
    if (recorder && recorder.state !== "inactive") recorder.stop();
    setRecording(false);
  }

  async function speakLatestGenieMessage() {
    const latest = [...genieMessages].reverse().find((entry) => entry.role === "assistant");
    if (!latest?.text || typeof api.synthesizeVoice !== "function") return;
    setVoiceBusy(true);
    setVoiceError("");
    try {
      const result = await api.synthesizeVoice(latest.text, "hi-IN");
      const bytes = atob(result.audio_base64);
      const binary = new Uint8Array(bytes.length);
      for (let index = 0; index < bytes.length; index += 1) binary[index] = bytes.charCodeAt(index);
      const audioUrl = URL.createObjectURL(new Blob([binary], { type: result.mime_type }));
      if (voiceAudioRef.current) {
        voiceAudioRef.current.src = audioUrl;
        await voiceAudioRef.current.play();
        setVoicePlaying(true);
      }
    } catch (err) {
      setVoiceError(err.message);
    } finally {
      setVoiceBusy(false);
    }
  }

  function toggleVoicePlayback() {
    if (!voiceAudioRef.current?.src) return;
    if (voiceAudioRef.current.paused) {
      voiceAudioRef.current.play();
      setVoicePlaying(true);
    } else {
      voiceAudioRef.current.pause();
      setVoicePlaying(false);
    }
  }

  async function sendGenieMessage(event) {
    event.preventDefault();
    const message = genieInput.trim();
    if (!message || genieBusy) return;
    setGenieInput("");
    setGenieMessages((current) => [...current, { role: "user", text: message }]);
    setGenieBusy(true);
    let streamed = false;
    try {
      if (typeof api.genieChatStream === "function") {
        streamed = true;
        setGenieMessages((current) => [...current, {
          role: "assistant",
          text: "",
          trace: [],
          preview: null,
          order: null,
        }]);
        await api.genieChatStream(message, genieConversationId || undefined, (eventData) => {
          if (eventData.type === "token") {
            setGenieMessages((current) => current.map((entry, index) =>
              index === current.length - 1
                ? { ...entry, text: `${entry.text}${eventData.text}` }
                : entry
            ));
          } else if (eventData.type === "tool_start" || eventData.type === "tool_end") {
            setGenieMessages((current) => current.map((entry, index) =>
              index === current.length - 1
                ? { ...entry, trace: [...(entry.trace || []), eventData] }
                : entry
            ));
          } else if (eventData.type === "complete") {
            setGenieConversationId(eventData.conversation_id);
            setGenieMessages((current) => current.map((entry, index) =>
              index === current.length - 1
                ? {
                    ...entry,
                    preview: eventData.preview,
                    order: eventData.order,
                    text: entry.text || (eventData.order
                      ? `Order placed: ${eventData.order.status}`
                      : eventData.preview
                        ? "Please review the order preview."
                        : "No preview was created."),
                  }
                : entry
            ));
          } else if (eventData.type === "error") {
            setGenieMessages((current) => current.map((entry, index) =>
              index === current.length - 1 ? { ...entry, text: eventData.message } : entry
            ));
          }
        });
      } else {
        const result = await api.genieChat(message, genieConversationId || undefined);
        setGenieConversationId(result.conversation_id);
        setGenieMessages((current) => [...current, {
          role: "assistant",
          text: result.message,
          preview: result.preview,
          order: result.order,
        }]);
      }
    } catch (err) {
      setGenieMessages((current) => streamed
        ? current.map((entry, index) => index === current.length - 1
          ? { ...entry, text: err.message }
          : entry)
        : [...current, { role: "assistant", text: err.message }]);
    } finally {
      setGenieBusy(false);
    }
  }

  async function createGroupOrder() {
    setLoading(true);
    setError("");
    try {
      setGroupOrder(await api.createGroupOrder());
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  async function joinGroupOrder(event) {
    event.preventDefault();
    if (!groupInviteToken.trim()) return;
    setLoading(true);
    setError("");
    try {
      const joined = await api.joinGroupOrder(groupInviteToken.trim());
      setGroupOrder(await api.getGroupOrder(joined.id));
      setGroupInviteToken("");
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  async function clearPreferenceMemory() {
    if (typeof api.clearPreferenceMemory !== "function") return;
    setLoading(true);
    try {
      await api.clearPreferenceMemory();
      setPreferenceMemory([]);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  async function saveProfile(event) {
    event.preventDefault();
    setLoading(true);
    setError("");
    try {
      setProfile(await api.updateProfile(profile));
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  const cartItems = cart?.items || [];
  const cartQuantity = useMemo(
    () => cartItems.reduce((sum, item) => sum + item.quantity, 0),
    [cartItems]
  );
  const quantityByDish = useMemo(
    () => Object.fromEntries(cartItems.map((item) => [item.dish_id, item])),
    [cartItems]
  );

  function cartContent() {
    return (
      <div className="cart-panel">
        <div className="cart-heading">
          <h2>Cart</h2>
          <span className="tabular">{cartQuantity} items</span>
        </div>
        {cartItems.length === 0 ? (
          <div className="empty-state"><strong>Your cart is empty</strong><p>Add dishes from one restaurant.</p></div>
        ) : (
          <>
            <div className="cart-items">
              {cartItems.map((item) => (
                <article className="cart-item" key={item.item_id}>
                  <div><strong>{item.dish_name}</strong><span className="tabular">{formatPaise(item.unit_price_paise)}</span></div>
                  <CartControls
                    quantity={item.quantity}
                    busy={loading}
                    onMinus={() => changeQuantity(item, item.quantity - 1)}
                    onPlus={() => changeQuantity(item, item.quantity + 1)}
                  />
                  <button className="text-button" type="button" onClick={() => removeItem(item)}>Remove</button>
                </article>
              ))}
            </div>
            <div className="bill">
              <div><span>Subtotal</span><span className="tabular">{formatPaise(cart.subtotal_paise)}</span></div>
              <div><span>Taxes</span><span className="tabular">{formatPaise(cart.estimated_tax_paise || 0)}</span></div>
              <div className="bill-total"><strong>Total</strong><strong className="tabular">{formatPaise(cart.total_paise)}</strong></div>
            </div>
            {preview ? (
              <div className="preview">
                <h3>Checkout preview</h3>
                <p className={preview.can_proceed ? "ok" : "error"} role="status">
                  {preview.can_proceed ? "Policy checks passed." : "Policy checks require attention."}
                </p>
                {preview.issues?.map((issue) => <p className="error" key={issue}>{displayErrorMessage(issue)}</p>)}
                {checkoutError && <p className="error" role="alert">{displayErrorMessage(checkoutError)}</p>}
                {preview.eta_minutes != null && (
                  <p>Estimated delivery: about {preview.eta_minutes} minutes. This is a deterministic estimate, not live routing.</p>
                )}
                {preview.requires_approval && (
                  <label className="high-value-acknowledgement">
                    <input
                      type="checkbox"
                      checked={highValueAcknowledged}
                      onChange={(event) => setHighValueAcknowledged(event.target.checked)}
                    />
                    I acknowledge and approve the order total of {formatPaise(preview.total_paise)}.
                  </label>
                )}
                <button
                  className="primary full"
                  type="button"
                  disabled={checkoutBusy || !preview.can_proceed || (preview.requires_approval && !highValueAcknowledged)}
                  onClick={approveAndPlace}
                >
                  {checkoutBusy ? "Submitting..." : preview.requires_approval ? "Confirm and place order" : "Approve and place order"}
                </button>
              </div>
            ) : (
              <button className="primary full" type="button" disabled={checkoutBusy} onClick={previewCheckout}>
                {checkoutBusy ? "Preparing preview..." : "Preview order"}
              </button>
            )}
          </>
        )}
      </div>
    );
  }

  if (!authenticated) {
    return (
      <AuthScreen
        notice={authNotice}
        onAuthenticated={() => {
          setAuthNotice("");
          setSessionChecking(true);
          setAuthenticated(true);
        }}
      />
    );
  }
  if (sessionChecking) {
    return (
      <main className="auth-shell">
        <section className="auth-panel">
          <p className="eyebrow">Twiggy Genie</p>
          <p role="status">Checking your session...</p>
        </section>
      </main>
    );
  }

  return (
    <div className="app-shell">
      <header className="topbar">
        <button className="brand" type="button" onClick={() => navigate("discover")} aria-label="Twiggy Genie Discover">Twiggy Genie</button>
        <nav aria-label="Main navigation">
          {TABS.map((item) => (
            <button
              key={item.id}
              type="button"
              className={tab === item.id ? "nav-tab active" : "nav-tab"}
              aria-current={tab === item.id ? "page" : undefined}
              onClick={() => navigate(item.id)}
            >
              {item.label}
            </button>
          ))}
        </nav>
        <button className="cart-mobile" type="button" onClick={() => setCartOpen(true)}>
          Cart · <span className="tabular">{cartQuantity}</span>
        </button>
      </header>

      {error && <div className="global-error" role="alert">{displayErrorMessage(error)}</div>}

      {tab === "discover" && (
        <main className="discover-layout">
          <section className="content-column">
            <form className="search-panel" onSubmit={runSearch}>
              <label>City<input value={search.city} onChange={(event) => setSearch({ ...search, city: event.target.value })} required /></label>
              <label>Cuisine<input value={search.cuisine} onChange={(event) => setSearch({ ...search, cuisine: event.target.value })} /></label>
              <label>Diet
                <select value={search.diet} onChange={(event) => setSearch({ ...search, diet: event.target.value })}>
                  <option value="">Any</option>
                  <option value="veg">Veg</option>
                  <option value="jain">Jain</option>
                  <option value="eggetarian">Eggetarian</option>
                  <option value="nonveg">Non-veg</option>
                </select>
              </label>
              <label>Price band
                <select value={search.maxPrice} onChange={(event) => setSearch({ ...search, maxPrice: event.target.value })}>
                  <option value="">All</option>
                  <option value="1">1</option>
                  <option value="2">2</option>
                  <option value="3">3</option>
                  <option value="4">4</option>
                </select>
              </label>
              <label>Minimum rating
                <input
                  type="number"
                  min="0"
                  max="5"
                  step="0.1"
                  value={search.minRating}
                  onChange={(event) => setSearch({ ...search, minRating: event.target.value })}
                />
              </label>
              <button className="primary" type="submit" disabled={loading}>{loading ? "Searching..." : "Search"}</button>
            </form>

            <div className="bento">
              <section className="restaurant-panel">
                <div className="section-heading"><h1>Restaurants</h1><span className="tabular">{restaurants.length}</span></div>
                {restaurants.length === 0 ? (
                  <div className="empty-state"><strong>No restaurants found</strong><p>Clear or change the active filters.</p></div>
                ) : (
                  <div className="restaurant-list">
                    {restaurants.map((restaurant) => (
                      <button
                        type="button"
                        key={restaurant.id}
                        className={selectedRestaurant?.id === restaurant.id ? "restaurant-card active" : "restaurant-card"}
                        onClick={() => openRestaurant(restaurant)}
                      >
                        <span>
                          <strong>{restaurant.name}</strong>
                          <small>{restaurant.cuisine} · Band {restaurant.price_band}</small>
                        </span>
                        <span className="tabular">{restaurant.rating.toFixed(1)}</span>
                      </button>
                    ))}
                  </div>
                )}
              </section>

              <section className="menu-panel">
                <div className="section-heading">
                  <h2>{selectedRestaurant?.name || "Menu"}</h2>
                  {menu && <span className="tabular">{menu.count} dishes</span>}
                </div>
                {!menu ? (
                  <div className="empty-state"><strong>Select a restaurant</strong></div>
                ) : menu.dishes.length === 0 ? (
                  <div className="empty-state"><strong>No dishes available</strong></div>
                ) : (
                  <div className="dish-grid">
                    {menu.dishes.map((dish) => {
                      const existing = quantityByDish[dish.id];
                      return (
                        <article className="dish-card" key={dish.id}>
                          <div className="dish-top">
                            <span className="diet-marker">{dish.veg_type}</span>
                            <span className="tabular">{formatRupees(dish.price)}</span>
                          </div>
                          <h3>{dish.name}</h3>
                          <p>{dish.allergens?.length ? `Allergens: ${dish.allergens.join(", ")}` : "No allergens declared"}</p>
                          <p>{dish.prep_minutes} min prep · rating {dish.rating.toFixed(1)}</p>
                          {existing ? (
                            <CartControls
                              quantity={existing.quantity}
                              busy={loading}
                              onMinus={() => changeQuantity(existing, existing.quantity - 1)}
                              onPlus={() => changeQuantity(existing, existing.quantity + 1)}
                            />
                          ) : (
                            <button className="primary add-button" type="button" disabled={loading} onClick={() => addDish(dish)}>Add</button>
                          )}
                        </article>
                      );
                    })}
                  </div>
                )}
              </section>
            </div>
          </section>
          <aside className="desktop-cart">{cartContent()}</aside>
        </main>
      )}

      {tab === "genie" && (
        <main className="genie-layout">
          <section className="genie-panel">
            <p className="eyebrow">Twiggy Genie</p>
            <h1>What would you like to eat?</h1>
            <p>Genie uses your saved diet and allergen preferences. It shows a real backend preview and waits for your explicit “yes” before placing an order.</p>
            <button className="secondary" type="button" onClick={loadWeatherContext} disabled={loading}>
              Optional weather context
            </button>
            {weatherContext && (
              weatherContext.available
                ? <p>Real weather: {weatherContext.city}, {weatherContext.temperature_c}°C. Optional ideas: {(weatherContext.suggested_categories || []).join(", ")}.</p>
                : <p>{weatherContext.reason}</p>
            )}
            <div className="genie-messages" aria-live="polite">
              {genieMessages.length === 0 && (
                <p className="empty-state">Try “Find a Jain-friendly South Indian meal in Mumbai.”</p>
              )}
              {genieMessages.map((entry, index) => (
                <article className={`genie-message ${entry.role}`} key={`${index}-${entry.role}`}>
                  <strong>{entry.role === "user" ? "You" : "Genie"}</strong>
                  <p className="genie-message-body">{displayErrorMessage(entry.text)}</p>
                  {entry.trace?.length > 0 && (
                    <details className="genie-trace">
                      <summary>Tool activity</summary>
                      {entry.trace.map((traceEntry, traceIndex) => (
                        <p key={`${traceEntry.type}-${traceIndex}`}>
                          {traceEntry.type === "tool_start" ? "Calling" : "Finished"} {traceEntry.tool}
                        </p>
                      ))}
                    </details>
                  )}
                  {entry.preview && (
                    <section className="genie-preview" aria-label="Order preview">
                      <h2>Order preview</h2>
                      <p>{entry.preview.restaurant_name}</p>
                      {entry.preview.items?.map((item) => (
                        <div className="genie-preview-item" key={item.item_id || item.dish_id}>
                          <span>{item.dish_name} × {item.quantity}</span>
                          <strong>{formatPaise(item.total_paise)}</strong>
                        </div>
                      ))}
                      <div className="genie-preview-total">
                        <span>Total</span><strong>{formatPaise(entry.preview.total_paise)}</strong>
                      </div>
                      {entry.preview.eta_minutes != null && (
                        <p>Estimated delivery: about {entry.preview.eta_minutes} minutes; not live routing.</p>
                      )}
                    </section>
                  )}
                  {entry.order && <p>Order ID: {entry.order.id} · {entry.order.status}</p>}
                </article>
              ))}
              {genieBusy && <p role="status">Genie is checking the menu and policies…</p>}
            </div>
            <form className="genie-input" onSubmit={sendGenieMessage}>
              <label htmlFor="genie-message">Message Genie</label>
              <textarea
                id="genie-message"
                rows="3"
                maxLength="4000"
                value={genieInput}
                onChange={(event) => setGenieInput(event.target.value)}
                disabled={genieBusy}
              />
              <div className="voice-controls">
                <button
                  className="secondary"
                  type="button"
                  disabled={voiceBusy || genieBusy}
                  onClick={recording ? stopVoiceRecording : startVoiceRecording}
                >
                  {recording ? "Stop recording" : "Record voice"}
                </button>
                <button
                  className="secondary"
                  type="button"
                  disabled={voiceBusy || genieMessages.length === 0}
                  onClick={toggleVoicePlayback}
                >
                  {voicePlaying ? "Pause" : "Play"}
                </button>
                <button
                  className="secondary"
                  type="button"
                  disabled={voiceBusy || genieBusy || genieMessages.length === 0}
                  onClick={speakLatestGenieMessage}
                >
                  Hear latest reply
                </button>
              </div>
              {voiceError && <p className="error" role="alert">{displayErrorMessage(voiceError)}</p>}
              {voiceBusy && <p role="status">Processing voice…</p>}
              <audio ref={voiceAudioRef} onEnded={() => setVoicePlaying(false)} />
              <button className="primary" type="submit" disabled={genieBusy || !genieInput.trim()}>
                {genieBusy ? "Working…" : "Send"}
              </button>
            </form>
          </section>
        </main>
      )}

      {tab === "orders" && (
        <main className="orders-layout">
          <div className="section-heading"><h1>Orders</h1><button className="text-button" type="button" onClick={loadOrders}>Refresh</button></div>
          {confirmedOrder && (
            <article className="confirmation" role="status">
              <h2>Order placed</h2>
              <div><span>Order ID</span><strong className="tabular">{confirmedOrder.id}</strong></div>
              <div><span>Status</span><strong>{confirmedOrder.status}</strong></div>
              <div><span>Total</span><strong className="tabular">{formatPaise(confirmedOrder.total_paise)}</strong></div>
            </article>
          )}
          {orders.length === 0 ? (
            <div className="empty-state"><strong>No orders</strong><p>Placed and cancelled orders appear here.</p></div>
          ) : (
            <div className="order-list">
              {orders.map((order) => (
                <article className="order-card" key={order.id}>
                  <div><span>Order ID</span><strong className="tabular">{order.id}</strong></div>
                  <div><span>Status</span><strong>{order.status}</strong></div>
                  <div><span>Total</span><strong className="tabular">{formatPaise(order.total_paise)}</strong></div>
                  {order.items?.map((item) => (
                    <div className="order-line" key={item.dish_id}>
                      <span>{item.dish_name || item.dish_id} × {item.quantity}</span>
                      <strong className="tabular">{formatPaise(item.total_paise)}</strong>
                    </div>
                  ))}
                  {order.eta_minutes != null && (
                    <div><span>Estimated delivery</span><strong>{order.eta_minutes} min{order.eta_is_estimate ? " (estimate)" : ""}</strong></div>
                  )}
                  {order.subtotal_paise !== null && order.subtotal_paise !== undefined && (
                    <div><span>Subtotal</span><strong className="tabular">{formatPaise(order.subtotal_paise)}</strong></div>
                  )}
                  {order.tax_paise !== null && order.tax_paise !== undefined && (
                    <div><span>Taxes</span><strong className="tabular">{formatPaise(order.tax_paise)}</strong></div>
                  )}
                  {order.delivery_charge_paise !== null && order.delivery_charge_paise !== undefined && (
                    <div><span>Delivery</span><strong className="tabular">{formatPaise(order.delivery_charge_paise)}</strong></div>
                  )}
                  {order.eta_minutes !== null && order.eta_minutes !== undefined && (
                    <div><span>ETA</span><strong className="tabular">{order.eta_minutes} min</strong></div>
                  )}
                  {order.status !== "CANCELLED" && order.status !== "PLACED" && (
                    <button className="secondary" type="button" disabled={loading} onClick={() => cancelOrder(order.id)}>Cancel</button>
                  )}
                </article>
              ))}
            </div>
          )}
        </main>
      )}

      {tab === "group" && (
        <main className="profile-layout">
          <section className="profile-panel">
            <h1>Group order</h1>
            <button className="primary" type="button" disabled={loading} onClick={createGroupOrder}>Create group order</button>
            <form onSubmit={joinGroupOrder}>
              <label>Invitation token
                <input value={groupInviteToken} onChange={(event) => setGroupInviteToken(event.target.value)} />
              </label>
              <button className="secondary" type="submit" disabled={loading || !groupInviteToken.trim()}>Join group</button>
            </form>
            {groupOrder && (
              <div>
                <p><strong>Group:</strong> {groupOrder.id}</p>
                {groupOrder.invite_token && <p><strong>Invite token:</strong> {groupOrder.invite_token}</p>}
                {groupOrder.status && <p><strong>Status:</strong> {groupOrder.status}</p>}
                {groupOrder.expires_at && <p><strong>Expires:</strong> {groupOrder.expires_at}</p>}
              </div>
            )}
          </section>
        </main>
      )}

      {tab === "profile" && profile && (
        <main className="profile-layout">
          <form className="profile-panel" onSubmit={saveProfile}>
            <h1>Profile</h1>
            <label>Diet
              <select value={profile.diet} onChange={(event) => setProfile({ ...profile, diet: event.target.value })}>
                <option value="veg">Veg</option>
                <option value="jain">Jain</option>
                <option value="eggetarian">Eggetarian</option>
                <option value="nonveg">Non-veg</option>
              </select>
            </label>
            <label>City<input value={profile.city || ""} onChange={(event) => setProfile({ ...profile, city: event.target.value })} /></label>
            <label>Address<input value={profile.address || ""} onChange={(event) => setProfile({ ...profile, address: event.target.value })} /></label>
            <label>Allergens
              <input value={(profile.allergens || []).join(", ")} onChange={(event) => setProfile({
                ...profile,
                allergens: event.target.value.split(",").map((value) => value.trim()).filter(Boolean),
              })} />
            </label>
            <label>Budget (paise)<input type="number" min="1" value={profile.budget_paise} onChange={(event) => setProfile({ ...profile, budget_paise: Number(event.target.value) })} /></label>
            <button className="primary" type="submit" disabled={loading}>{loading ? "Saving..." : "Save profile"}</button>
          </form>
          <section className="profile-panel" aria-label="Preference memory">
            <h2>Preference memory</h2>
            {preferenceMemory.length === 0 ? (
              <p className="empty-state">No usual order has been learned yet.</p>
            ) : preferenceMemory.map((memory) => (
              <div key={memory.key}>
                <strong>{memory.key}</strong>
                <p>{memory.value?.restaurant_name || "Saved restaurant"}: {(memory.value?.dish_names || []).join(", ")}</p>
              </div>
            ))}
            <button className="secondary" type="button" disabled={loading || preferenceMemory.length === 0} onClick={clearPreferenceMemory}>
              Clear learned preferences
            </button>
          </section>
          <button className="secondary" type="button" disabled={logoutBusy} onClick={signOut}>
            {logoutBusy ? "Signing out..." : "Sign out"}
          </button>
        </main>
      )}

      {cartOpen && (
        <div className="drawer-backdrop" role="presentation" onMouseDown={(event) => {
          if (event.target === event.currentTarget) setCartOpen(false);
        }}>
          <aside className="cart-drawer" role="dialog" aria-modal="true" aria-label="Shopping cart">
            <button className="drawer-close" type="button" onClick={() => setCartOpen(false)} aria-label="Close cart">Close</button>
            {cartContent()}
          </aside>
        </div>
      )}
    </div>
  );
}
