import { renderDashboard } from "./dashboard.js";

export async function submitLogin(event) {
  event.preventDefault();
  const response = await fetch("/api/login", { method: "POST" });
  const data = await response.json();
  renderDashboard(data.user);
}

export function loadProfile(userId) {
  return axios.get(`/api/users/${userId}`);
}
