/**
 * Thin wrapper around the FastAPI backend.
 *
 * All calls go to http://127.0.0.1:8000 in development. If the backend
 * ever moves, change BASE_URL here — nowhere else.
 *
 * Each function returns the parsed response body (an object). Errors
 * are rethrown so the caller can catch and display them.
 */

import axios from "axios";

const BASE_URL = "http://127.0.0.1:8000";

const http = axios.create({
  baseURL: BASE_URL,
  timeout: 120000, // Gemini can take 20s+ on the free tier
  headers: { "Content-Type": "application/json" },
});

export async function askQuestion(question) {
  const response = await http.post("/ask", { question });
  return response.data;
}

export async function analyzeImpact(functionName, maxHops = 3) {
  const response = await http.post("/impact", {
    function_name: functionName,
    max_hops: maxHops,
  });
  return response.data;
}

export async function fetchGraph(limit = 500) {
  const response = await http.get("/graph", { params: { limit } });
  return response.data;
}