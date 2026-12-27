const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || "").replace(/\/$/, "");

export function getToken() {
  return localStorage.getItem("twiggy_token") || "";
}

export function setToken(token) {
  if (token) localStorage.setItem("twiggy_token", token);
  else localStorage.removeItem("twiggy_token");
}

function notifyUnauthorized(path, token, response) {
  if (
    response.status === 401 &&
    token &&
    path !== "/api/auth/login" &&
    path !== "/api/auth/signup" &&
    typeof window !== "undefined"
  ) {
    window.dispatchEvent(new Event("twiggy:unauthorized"));
  }
}

async function request(path, options = {}) {
  const token = getToken();
  const isAuthBootstrapRequest = path === "/api/auth/login" || path === "/api/auth/signup";
  const headers = {
    ...(options.body ? { "Content-Type": "application/json" } : {}),
    ...(token && !isAuthBootstrapRequest ? { Authorization: `Bearer ${token}` } : {}),
    ...(options.headers || {}),
  };

  const response = await fetch(`${API_BASE_URL}${path}`, { ...options, headers });
  const text = await response.text();
  let data = null;
  if (text) {
    try {
      data = JSON.parse(text);
    } catch {
      data = { detail: text };
    }
  }

  if (!response.ok) {
    notifyUnauthorized(path, token, response);
    const detail = typeof data?.detail === "string" ? data.detail : data?.detail?.message;
    throw new Error(detail || `Request failed (${response.status})`);
  }
  return data;
}

export const api = {
  signup: (email, password) => request("/api/auth/signup", {
    method: "POST",
    body: JSON.stringify({ email, password }),
  }),
  login: (email, password) => request("/api/auth/login", {
    method: "POST",
    body: JSON.stringify({ email, password }),
  }),
  logout: () => request("/api/auth/logout", { method: "POST" }),
  getProfile: () => request("/api/profile"),
  updateProfile: (profile) => request("/api/profile", {
    method: "PUT",
    body: JSON.stringify(profile),
  }),
  searchRestaurants: (params) => {
    const query = new URLSearchParams();
    Object.entries(params).forEach(([key, value]) => {
      if (value !== undefined && value !== null && value !== "") query.set(key, value);
    });
    return request(`/api/restaurants?${query.toString()}`);
  },
  getMenu: (restaurantId) => request(`/api/restaurants/${encodeURIComponent(restaurantId)}/menu`),
  createCart: () => request("/api/carts", { method: "POST" }),
  getCart: (cartId) => request(`/api/carts/${encodeURIComponent(cartId)}/details`),
  addCartItem: (cartId, dishId, quantity) => request(`/api/carts/${encodeURIComponent(cartId)}/items`, {
    method: "POST",
    body: JSON.stringify({ dish_id: dishId, quantity }),
  }),
  updateCartItem: (cartId, itemId, quantity) => request(
    `/api/carts/${encodeURIComponent(cartId)}/items/${encodeURIComponent(itemId)}`,
    { method: "PUT", body: JSON.stringify({ quantity }) }
  ),
  removeCartItem: (cartId, itemId) => request(
    `/api/carts/${encodeURIComponent(cartId)}/items/${encodeURIComponent(itemId)}`,
    { method: "DELETE" }
  ),
  previewOrder: (cartId) => request(`/api/carts/${encodeURIComponent(cartId)}/preview`, { method: "POST" }),
  placePendingOrder: (previewId, idempotencyKey) => request(
    `/api/previews/${encodeURIComponent(previewId)}/place`,
    { method: "POST", body: JSON.stringify({ idempotency_key: idempotencyKey }) }
  ),
  approveOrder: (orderId, acknowledgedTotalPaise) => request(
    `/api/orders/${encodeURIComponent(orderId)}/approve`,
    {
      method: "POST",
      ...(acknowledgedTotalPaise ? { body: JSON.stringify({ acknowledged_total_paise: acknowledgedTotalPaise }) } : {})
    }
  ),
  placeApprovedOrder: (orderId) => request(`/api/orders/${encodeURIComponent(orderId)}/place`, { method: "POST" }),
  getOrder: (orderId) => request(`/api/orders/${encodeURIComponent(orderId)}`),
  listOrders: () => request("/api/orders"),
  cancelOrder: (orderId) => request(`/api/orders/${encodeURIComponent(orderId)}`, { method: "DELETE" }),
  genieChat: (message, conversationId) => request("/api/genie/chat", {
    method: "POST",
    body: JSON.stringify({
      message,
      ...(conversationId ? { conversation_id: conversationId } : {}),
    }),
  }),
  genieChatStream: async (message, conversationId, onEvent) => {
    const token = getToken();
    const response = await fetch(`${API_BASE_URL}/api/genie/chat/stream`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
      body: JSON.stringify({
        message,
        ...(conversationId ? { conversation_id: conversationId } : {}),
      }),
    });
    if (!response.ok) {
      notifyUnauthorized("/api/genie/chat/stream", token, response);
      throw new Error(`Stream request failed (${response.status})`);
    }
    if (!response.body) throw new Error("This browser does not support streaming responses");

    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    while (true) {
      const { done, value } = await reader.read();
      buffer += decoder.decode(value || new Uint8Array(), { stream: !done });
      const chunks = buffer.split("\n\n");
      buffer = chunks.pop() || "";
      for (const chunk of chunks) {
        const line = chunk.split("\n").find((item) => item.startsWith("data: "));
        if (line) onEvent(JSON.parse(line.slice(6)));
      }
      if (done) break;
    }
  },
  streamOrder: async (orderId, onEvent) => {
    const token = getToken();
    const response = await fetch(`${API_BASE_URL}/api/orders/${encodeURIComponent(orderId)}/stream`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
    if (!response.ok) {
      notifyUnauthorized(`/api/orders/${encodeURIComponent(orderId)}/stream`, token, response);
      throw new Error(`Order stream failed (${response.status})`);
    }
    if (!response.body) throw new Error("This browser does not support streaming responses");

    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    while (true) {
      const { done, value } = await reader.read();
      buffer += decoder.decode(value || new Uint8Array(), { stream: !done });
      const chunks = buffer.split("\n\n");
      buffer = chunks.pop() || "";
      for (const chunk of chunks) {
        const line = chunk.split("\n").find((item) => item.startsWith("data: "));
        if (line) onEvent(JSON.parse(line.slice(6)));
      }
      if (done) break;
    }
  },
  getPreferenceMemory: () => request("/api/profile/preferences/memory"),
  clearPreferenceMemory: () => request("/api/profile/preferences/memory", { method: "DELETE" }),
  transcribeVoice: (formData) => {
    const token = getToken();
    return fetch(`${API_BASE_URL}/api/voice/transcribe`, {
      method: "POST",
      headers: token ? { Authorization: `Bearer ${token}` } : {},
      body: formData,
    }).then(async (response) => {
      const data = await response.json().catch(() => null);
      if (!response.ok) {
        notifyUnauthorized("/api/voice/transcribe", token, response);
        throw new Error(data?.detail || `Voice transcription failed (${response.status})`);
      }
      return data;
    });
  },
  synthesizeVoice: (text, languageCode = "hi-IN") => request("/api/voice/synthesize", {
    method: "POST",
    body: JSON.stringify({ text, language_code: languageCode }),
  }),
  createGroupOrder: () => request("/api/groups", { method: "POST" }),
  joinGroupOrder: (inviteToken) => request("/api/groups/join", {
    method: "POST",
    body: JSON.stringify({ invite_token: inviteToken }),
  }),
  getGroupOrder: (groupId) => request(`/api/groups/${encodeURIComponent(groupId)}`),
  addGroupContribution: (groupId, dishId, quantity) => request(`/api/groups/${encodeURIComponent(groupId)}/contributions`, {
    method: "POST",
    body: JSON.stringify({ dish_id: dishId, quantity }),
  }),
  removeGroupContribution: (groupId, dishId) => request(
    `/api/groups/${encodeURIComponent(groupId)}/contributions/${encodeURIComponent(dishId)}`,
    { method: "DELETE" }
  ),
  previewGroupOrder: (groupId) => request(`/api/groups/${encodeURIComponent(groupId)}/preview`, { method: "POST" }),
  checkoutGroupOrder: (groupId, idempotencyKey) => request(`/api/groups/${encodeURIComponent(groupId)}/checkout`, {
    method: "POST",
    body: JSON.stringify({ idempotency_key: idempotencyKey }),
  }),
  getWeatherRecommendations: (city) => request(
    `/api/weather/recommendations?city=${encodeURIComponent(city)}`
  ),
};
