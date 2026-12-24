import axios from "axios";

const API = import.meta.env.VITE_API;

export const login = (email) => axios.post(`${API}/api/auth/login`, { email });
export const removeTask = (id) => axios.delete(`/api/tasks/${id}`);
