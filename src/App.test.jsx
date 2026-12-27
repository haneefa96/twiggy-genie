import React, { act } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { createRoot } from "react-dom/client";

globalThis.IS_REACT_ACT_ENVIRONMENT = true;

const mocks = vi.hoisted(() => ({
  api: {
    signup: vi.fn(),
    login: vi.fn(),
    logout: vi.fn(),
    getProfile: vi.fn(),
    updateProfile: vi.fn(),
    searchRestaurants: vi.fn(),
    getMenu: vi.fn(),
    createCart: vi.fn(),
    getCart: vi.fn(),
    addCartItem: vi.fn(),
    updateCartItem: vi.fn(),
    removeCartItem: vi.fn(),
    previewOrder: vi.fn(),
    placePendingOrder: vi.fn(),
    approveOrder: vi.fn(),
    placeApprovedOrder: vi.fn(),
    getOrder: vi.fn(),
    listOrders: vi.fn(),
    cancelOrder: vi.fn(),
    genieChat: vi.fn(),
  },
  getToken: vi.fn(),
  setToken: vi.fn(),
}));

vi.mock("./api", () => mocks);

import App from "./App";
import { api, getToken, setToken } from "./api";

const restaurant = {
  id: "R001",
  name: "Actual restaurant fixture",
  city: "Mumbai",
  cuisine: "South Indian",
  rating: 4.2,
  price_band: 2,
};
const dishes = [
  {
    id: "D0001",
    name: "Actual vegetarian fixture",
    price: 250,
    veg_type: "veg",
    allergens: [],
    prep_minutes: 20,
    rating: 4.1,
  },
  {
    id: "D0002",
    name: "Actual non-veg fixture",
    price: 400,
    veg_type: "nonveg",
    allergens: [],
    prep_minutes: 25,
    rating: 4.3,
  },
];

function makeCart(items = []) {
  const subtotal = items.reduce((sum, item) => sum + item.quantity * item.unit_price_paise, 0);
  return {
    cart_id: "cart-test",
    restaurant_id: items.length ? "R001" : null,
    version: 1,
    items,
    subtotal_paise: subtotal,
    estimated_tax_paise: 0,
    total_paise: subtotal,
  };
}

function button(container, label) {
  const found = [...container.querySelectorAll("button")].find((candidate) =>
    candidate.getAttribute("aria-label") === label || candidate.textContent.trim() === label
  );
  if (!found) throw new Error(`Button not found: ${label}`);
  return found;
}

async function click(container, label) {
  await act(async () => {
    button(container, label).click();
    await new Promise((resolve) => setTimeout(resolve, 0));
  });
}

async function selectRestaurant(container) {
  await act(async () => {
    container.querySelector(".restaurant-card").click();
    await new Promise((resolve) => setTimeout(resolve, 0));
  });
}

async function changeLabel(container, labelText, value) {
  const label = [...container.querySelectorAll("label")].find((candidate) =>
    candidate.textContent.trim().startsWith(labelText)
  );
  if (!label) throw new Error(`Label not found: ${labelText}`);
  const control = label.querySelector("input, select");
  await act(async () => {
    const prototype = control.tagName === "SELECT"
      ? window.HTMLSelectElement.prototype
      : window.HTMLInputElement.prototype;
    const setter = Object.getOwnPropertyDescriptor(prototype, "value").set;
    setter.call(control, value);
    control.dispatchEvent(new Event("input", { bubbles: true }));
    control.dispatchEvent(new Event("change", { bubbles: true }));
  });
}

async function changeTextarea(container, labelText, value) {
  const label = [...container.querySelectorAll("label")].find((candidate) =>
    candidate.textContent.trim().startsWith(labelText)
  );
  if (!label) throw new Error(`Label not found: ${labelText}`);
  const control = container.querySelector(`#${label.htmlFor}`);
  await act(async () => {
    const setter = Object.getOwnPropertyDescriptor(window.HTMLTextAreaElement.prototype, "value").set;
    setter.call(control, value);
    control.dispatchEvent(new Event("input", { bubbles: true }));
    control.dispatchEvent(new Event("change", { bubbles: true }));
  });
}

async function renderApp(token = "test-token") {
  localStorage.clear();
  getToken.mockReturnValue(token);
  const host = document.createElement("div");
  document.body.appendChild(host);
  const root = createRoot(host);
  await act(async () => {
    root.render(<App />);
    await new Promise((resolve) => setTimeout(resolve, 0));
  });
  return {
    host,
    async dispose() {
      await act(async () => root.unmount());
      host.remove();
    },
  };
}

let cartState;
let profileState;
let orderState;

function makeStorage() {
  const entries = new Map();
  return {
    getItem: (key) => entries.has(key) ? entries.get(key) : null,
    setItem: (key, value) => entries.set(key, String(value)),
    removeItem: (key) => entries.delete(key),
    clear: () => entries.clear(),
  };
}

beforeEach(() => {
  vi.stubGlobal("localStorage", makeStorage());
  vi.clearAllMocks();
  localStorage.clear();
  window.history.replaceState({}, "", "/discover");
  cartState = makeCart();
  profileState = {
    user_id: "user-test",
    diet: "veg",
    allergens: [],
    city: "Mumbai",
    address: null,
    budget_paise: 100000,
  };
  orderState = {
    id: "order-test",
    status: "PENDING",
    approved_by_user: false,
    placed_at: null,
    total_paise: 25000,
    items: [{ dish_id: "D0001", dish_name: "Actual vegetarian fixture", quantity: 1, total_paise: 25000 }],
  };

  api.signup.mockResolvedValue({ id: "user-test" });
  api.login.mockResolvedValue({ token: "issued-token" });
  api.logout.mockResolvedValue({ message: "Logged out successfully" });
  api.getProfile.mockImplementation(async () => profileState);
  api.updateProfile.mockImplementation(async (next) => (profileState = next));
  api.searchRestaurants.mockResolvedValue({ restaurants: [restaurant], count: 1 });
  api.getMenu.mockResolvedValue({ restaurant_id: "R001", count: dishes.length, dishes });
  api.createCart.mockResolvedValue({ id: "cart-test" });
  api.getCart.mockImplementation(async () => ({
    ...cartState,
    items: cartState.items.map((item) => ({ ...item })),
  }));
  api.addCartItem.mockImplementation(async (_cart, dishId, quantity) => {
    const dish = dishes.find((entry) => entry.id === dishId);
    const existing = cartState.items.find((entry) => entry.dish_id === dishId);
    if (existing) existing.quantity += quantity;
    else cartState.items.push({
      item_id: `item-${dishId}`,
      dish_id: dishId,
      dish_name: dish.name,
      quantity,
      unit_price_paise: dish.price * 100,
    });
    cartState = makeCart(cartState.items);
    return { cart_id: "cart-test" };
  });
  api.updateCartItem.mockImplementation(async (_cart, itemId, quantity) => {
    const item = cartState.items.find((entry) => entry.item_id === itemId);
    item.quantity = quantity;
    cartState = makeCart(cartState.items);
  });
  api.removeCartItem.mockImplementation(async (_cart, itemId) => {
    cartState = makeCart(cartState.items.filter((entry) => entry.item_id !== itemId));
  });
  api.previewOrder.mockResolvedValue({
    id: "preview-test",
    can_proceed: true,
    issues: [],
    requires_approval: false,
  });
  api.placePendingOrder.mockImplementation(async () => ({ id: orderState.id }));
  api.getOrder.mockImplementation(async () => orderState);
  api.approveOrder.mockImplementation(async () => {
    orderState = { ...orderState, approved_by_user: true, status: "CONFIRMED" };
    return orderState;
  });
  api.placeApprovedOrder.mockImplementation(async () => {
    orderState = { ...orderState, status: "PLACED", placed_at: "2026-12-26T00:00:00Z" };
    return orderState;
  });
  api.listOrders.mockResolvedValue([]);
  api.cancelOrder.mockResolvedValue({ id: "order-test", status: "CANCELLED" });
  api.genieChat.mockResolvedValue({
    conversation_id: "conversation-test",
    message: "I found a preview. Reply yes to confirm.",
    awaiting_confirmation: true,
    preview: {
      restaurant_name: "Actual restaurant fixture",
      total_paise: 25000,
      items: [{ dish_id: "D0001", dish_name: "Actual vegetarian fixture", quantity: 1, total_paise: 25000 }],
    },
  });
});

afterEach(() => {
  document.body.innerHTML = "";
  vi.unstubAllGlobals();
});

describe("Twiggy Genie frontend integration boundaries", () => {
  it("renders sign-in without a token and makes no protected requests", async () => {
    const app = await renderApp("");

    expect(app.host.textContent).toContain("Sign in");
    expect(app.host.querySelector('input[type="email"]')).not.toBeNull();
    expect(api.getProfile).not.toHaveBeenCalled();
    await app.dispose();
  });

  it("keeps protected pages hidden while validating a stored token", async () => {
    let resolveProfile;
    api.getProfile.mockImplementation(() => new Promise((resolve) => {
      resolveProfile = resolve;
    }));
    const app = await renderApp();

    expect(app.host.textContent).toContain("Checking your session...");
    expect(app.host.querySelector('nav[aria-label="Main navigation"]')).toBeNull();

    await act(async () => {
      resolveProfile(profileState);
      await new Promise((resolve) => setTimeout(resolve, 0));
    });
    expect(app.host.querySelector('nav[aria-label="Main navigation"]')).not.toBeNull();
    await app.dispose();
  });

  it("authenticates through signup and login, then loads actual app data", async () => {
    getToken.mockReturnValue("");
    const app = await renderApp("");
    await click(app.host, "Sign up");
    await changeLabel(app.host, "Email", "quality-test@example.com");
    await changeLabel(app.host, "Password", "quality-password-123");
    await click(app.host, "Create account");

    expect(api.signup).toHaveBeenCalledWith("quality-test@example.com", "quality-password-123");
    expect(api.login).toHaveBeenCalledWith("quality-test@example.com", "quality-password-123");
    expect(setToken).toHaveBeenCalledWith("issued-token");
    expect(api.getProfile).toHaveBeenCalled();
    expect(api.searchRestaurants).toHaveBeenCalledWith(expect.objectContaining({ city: "Mumbai", diet: "veg" }));
    await app.dispose();
  });

  it("sends city, cuisine, price and diet filters and renders the selected menu", async () => {
    const app = await renderApp();
    await changeLabel(app.host, "City", "Mumbai");
    await changeLabel(app.host, "Cuisine", "South Indian");
    await changeLabel(app.host, "Diet", "veg");
    await changeLabel(app.host, "Price band", "2");
    await changeLabel(app.host, "Minimum rating", "4.5");
    await click(app.host, "Search");

    expect(api.searchRestaurants).toHaveBeenLastCalledWith({
      city: "Mumbai",
      cuisine: "South Indian",
      diet: "veg",
      max_price_band: "2",
      min_rating: "4.5",
    });
    await selectRestaurant(app.host);
    expect(api.getMenu).toHaveBeenCalledWith("R001");
    expect(app.host.textContent).toContain("Actual vegetarian fixture");
    expect(app.host.textContent).toContain("Actual non-veg fixture");
    await app.dispose();
  });

  it("adds a dish, updates quantity, shows backend totals, and removes it", async () => {
    const app = await renderApp();
    await selectRestaurant(app.host);
    const addButton = [...app.host.querySelectorAll(".dish-card")][0].querySelector("button");
    await act(async () => {
      addButton.click();
      await new Promise((resolve) => setTimeout(resolve, 0));
    });

    expect(api.addCartItem).toHaveBeenCalledWith("cart-test", "D0001", 1);
    expect(app.host.textContent).toContain("₹250.00");
    await click(app.host, "Increase quantity");
    expect(api.updateCartItem).toHaveBeenCalledWith("cart-test", "item-D0001", 2);
    expect(app.host.textContent).toContain("₹500.00");
    await click(app.host, "Decrease quantity");
    expect(api.updateCartItem).toHaveBeenLastCalledWith("cart-test", "item-D0001", 1);
    const secondAddButton = [...app.host.querySelectorAll(".dish-card")][1].querySelector(".add-button");
    await act(async () => {
      secondAddButton.click();
      await new Promise((resolve) => setTimeout(resolve, 0));
    });
    expect(api.addCartItem).toHaveBeenLastCalledWith("cart-test", "D0002", 1);
    expect(app.host.querySelector(".cart-mobile").textContent).toContain("Cart · 2");
    expect(app.host.textContent).toContain("₹650.00");

    await click(app.host, "Remove");
    expect(api.removeCartItem).toHaveBeenCalledWith("cart-test", "item-D0001");
    expect(app.host.querySelector(".cart-mobile").textContent).toContain("Cart · 1");
    expect(app.host.querySelector(".cart-items").textContent).toContain("Actual non-veg fixture");
    expect(app.host.querySelector(".cart-items").textContent).not.toContain("Actual vegetarian fixture");
    expect(app.host.textContent).toContain("₹400.00");

    await click(app.host, "Remove");
    expect(api.removeCartItem).toHaveBeenCalledWith("cart-test", "item-D0002");
    expect(app.host.textContent).toContain("Your cart is empty");
    await app.dispose();
  });

  it("keeps a failed policy preview from enabling order approval", async () => {
    cartState = makeCart([{
      item_id: "item-D0002",
      dish_id: "D0002",
      dish_name: "Actual non-veg fixture",
      quantity: 1,
      unit_price_paise: 40000,
    }]);
    api.previewOrder.mockResolvedValue({
      id: "preview-rejected",
      can_proceed: false,
      issues: ["Diet restriction does not permit this dish"],
      requires_approval: false,
    });
    const app = await renderApp();
    await click(app.host, "Cart · 1");
    await click(app.host, "Preview order");

    expect(app.host.textContent).toContain("Diet restriction does not permit this dish");
    expect(button(app.host, "Approve and place order").disabled).toBe(true);
    expect(api.placePendingOrder).not.toHaveBeenCalled();
    await app.dispose();
  });

  it("requires a preview and performs pending, explicit approval, then placement once", async () => {
    cartState = makeCart([{
      item_id: "item-D0001",
      dish_id: "D0001",
      dish_name: "Actual vegetarian fixture",
      quantity: 1,
      unit_price_paise: 25000,
    }]);
    const app = await renderApp();
    await click(app.host, "Cart · 1");
    await click(app.host, "Preview order");

    const submit = button(app.host, "Approve and place order");
    await act(async () => {
      submit.click();
      submit.click();
      await new Promise((resolve) => setTimeout(resolve, 0));
    });

    expect(api.placePendingOrder).toHaveBeenCalledTimes(1);
    expect(api.placePendingOrder).toHaveBeenCalledWith("preview-test", expect.any(String));
    expect(api.getOrder).toHaveBeenCalledWith("order-test");
    expect(api.approveOrder).toHaveBeenCalledTimes(1);
    expect(api.placeApprovedOrder).toHaveBeenCalledTimes(1);
    await click(app.host, "Orders");
    expect(app.host.textContent).toContain("Order placed");
    await app.dispose();
  });

  it("requires an explicit high-value acknowledgement and sends the exact total", async () => {
    cartState = makeCart([{
      item_id: "item-D0001",
      dish_id: "D0001",
      dish_name: "Actual vegetarian fixture",
      quantity: 9,
      unit_price_paise: 25000,
    }]);
    api.previewOrder.mockResolvedValue({
      id: "preview-high-value",
      can_proceed: true,
      issues: [],
      requires_approval: true,
      total_paise: 225000,
    });

    const app = await renderApp();
    await click(app.host, "Cart · 9");
    await click(app.host, "Preview order");
    const submit = button(app.host, "Confirm and place order");
    expect(submit.disabled).toBe(true);

    const checkbox = app.host.querySelector(".high-value-acknowledgement input");
    await act(async () => {
      checkbox.click();
      await new Promise((resolve) => setTimeout(resolve, 0));
    });
    expect(submit.disabled).toBe(false);
    await click(app.host, "Confirm and place order");
    expect(api.approveOrder).toHaveBeenCalledWith("order-test", 225000);
    await app.dispose();
  });

  it("surfaces authentication and API errors instead of showing success", async () => {
    getToken.mockReturnValue("");
    api.login.mockRejectedValue(new Error("Invalid email or password"));
    const authApp = await renderApp("");
    await changeLabel(authApp.host, "Email", "bad@example.com");
    await changeLabel(authApp.host, "Password", "wrong-password");
    await act(async () => {
      authApp.host.querySelector("form button[type='submit']").click();
      await new Promise((resolve) => setTimeout(resolve, 0));
    });
    expect(authApp.host.textContent).toContain("Invalid email or password");
    await authApp.dispose();

    api.searchRestaurants.mockRejectedValue(new Error("Search service unavailable"));
    const app = await renderApp();
    await click(app.host, "Search");
    expect(app.host.textContent).toContain("Search service unavailable");
    await app.dispose();
  });

  it("returns to sign-in and clears user cart state after an unauthorized response", async () => {
    const app = await renderApp();
    localStorage.setItem("twiggy_cart_id", "cart-test");
    await act(async () => {
      window.dispatchEvent(new Event("twiggy:unauthorized"));
    });

    expect(app.host.textContent).toContain("Sign in");
    expect(app.host.querySelector('input[type="email"]')).not.toBeNull();
    expect(setToken).toHaveBeenCalledWith("");
    expect(localStorage.getItem("twiggy_cart_id")).toBeNull();
    await app.dispose();
  });

  it("revokes the backend session and returns to sign-in on logout", async () => {
    const app = await renderApp();
    await click(app.host, "Profile");
    await click(app.host, "Sign out");

    expect(api.logout).toHaveBeenCalledTimes(1);
    expect(setToken).toHaveBeenLastCalledWith("");
    expect(app.host.querySelector('input[type="email"]')).not.toBeNull();
    expect(window.location.pathname).toBe("/");
    await app.dispose();
  });

  it("loads order history and cancels an order when permitted", async () => {
    api.listOrders.mockResolvedValue([{
      id: "order-pending",
      status: "PENDING",
      total_paise: 25000,
      items: [{ dish_id: "D0001", dish_name: "Actual vegetarian fixture", quantity: 1, total_paise: 25000 }],
    }]);
    const app = await renderApp();
    await click(app.host, "Orders");

    expect(api.listOrders).toHaveBeenCalled();
    expect(app.host.textContent).toContain("order-pending");
    expect(app.host.textContent).toContain("Actual vegetarian fixture × 1");
    await click(app.host, "Cancel");
    expect(api.cancelOrder).toHaveBeenCalledWith("order-pending");
    expect(api.listOrders).toHaveBeenCalledTimes(2);
    await app.dispose();
  });

  it("opens an accessible mobile cart drawer", async () => {
    const app = await renderApp();
    await act(async () => {
      app.host.querySelector(".cart-mobile").click();
    });
    expect(app.host.querySelector('[role="dialog"][aria-label="Shopping cart"]')).not.toBeNull();
    await click(app.host, "Close cart");
    expect(app.host.querySelector('[role="dialog"][aria-label="Shopping cart"]')).toBeNull();
    await app.dispose();
  });

  it("uses multi-turn Genie chat and displays the real order preview before confirmation", async () => {
    api.genieChat
      .mockResolvedValueOnce({
        conversation_id: "conversation-test",
        message: "Review this order preview. Reply yes to place it.",
        awaiting_confirmation: true,
        preview: {
          restaurant_name: "Actual restaurant fixture",
          total_paise: 25000,
          items: [{ item_id: "item-D0001", dish_id: "D0001", dish_name: "Actual vegetarian fixture", quantity: 1, total_paise: 25000 }],
        },
      })
      .mockResolvedValueOnce({
        conversation_id: "conversation-test",
        message: "Order placed.",
        awaiting_confirmation: false,
        order: { id: "order-genie", status: "PLACED" },
      });

    const app = await renderApp();
    await click(app.host, "Genie");
    await changeTextarea(app.host, "Message Genie", "Find a vegetarian meal");
    await click(app.host, "Send");
    expect(api.genieChat).toHaveBeenNthCalledWith(1, "Find a vegetarian meal", undefined);
    expect(app.host.textContent).toContain("Order preview");
    expect(app.host.textContent).toContain("Actual vegetarian fixture × 1");

    await changeTextarea(app.host, "Message Genie", "yes");
    await click(app.host, "Send");
    expect(api.genieChat).toHaveBeenNthCalledWith(2, "yes", "conversation-test");
    expect(app.host.textContent).toContain("Order ID: order-genie");
    await app.dispose();
  });
});
