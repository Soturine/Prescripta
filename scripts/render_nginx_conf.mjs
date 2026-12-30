// Escreve a origem da API (VITE_API_URL) na política de conexão do nginx.
import fs from "node:fs";

const [source, target] = process.argv.slice(2);
const api = new URL(process.env.VITE_API_URL || "http://localhost:8000/api", "http://localhost:8080");
if (!/^https?:$/.test(api.protocol)) throw new Error(`VITE_API_URL inválida: ${api.href}`);
const loopback = ["localhost", "127.0.0.1"];
const hosts = loopback.includes(api.hostname) ? loopback : [api.hostname];
const origins = hosts.map((host) => `${api.protocol}//${host}${api.port ? `:${api.port}` : ""}`).join(" ");
const template = fs.readFileSync(source, "utf8");
if (!template.includes("__API_ORIGINS__")) throw new Error("Marcador __API_ORIGINS__ ausente no nginx.conf");
fs.writeFileSync(target, template.replaceAll("__API_ORIGINS__", origins));
