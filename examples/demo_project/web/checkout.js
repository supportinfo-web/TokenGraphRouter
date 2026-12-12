import { showToast } from "./toast.js";

export async function submitCheckout(event) {
  event.preventDefault();
  const response = await fetch("/api/checkout", { method: "POST" });
  const order = await response.json();
  showToast(`Order ${order.id} confirmed`);
}

export function loadOrders(userId) {
  return axios.get(`/api/users/${userId}/orders`);
}

export async function cancelOrder(orderId) {
  return axios.post(`/api/orders/${orderId}/cancel`);
}
