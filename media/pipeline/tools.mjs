import { spawn, spawnSync } from "node:child_process";

export const THREADS = process.env.MEDIA_THREADS ?? "4";

export function run(command, args, options = {}) {
  const result = spawnSync(command, args, { encoding: "utf8", maxBuffer: 1 << 28, ...options });
  if (result.status !== 0) throw new Error(`${command} falhou:\n${result.stderr ?? ""}${result.error ?? ""}`);
  return result;
}
export const ffmpeg = (args) => run("ffmpeg", ["-hide_banner", "-nostdin", "-y", ...args]);
export const probe = (file) => JSON.parse(run("ffprobe", ["-v", "error", "-show_streams", "-show_format", "-show_chapters", "-of", "json", file]).stdout);
export const pipeTo = (args) => spawn("ffmpeg", ["-hide_banner", "-loglevel", "error", "-y", ...args], { stdio: ["pipe", "inherit", "inherit"] });

/** Duas passadas do EBU R128: a primeira mede, a segunda aplica um ganho linear. */
export function measure(file) {
  const { stderr } = ffmpeg(["-i", file, "-af", "loudnorm=I=-16:TP=-1.5:LRA=11:print_format=json", "-vn", "-f", "null", "-"]);
  return JSON.parse(stderr.slice(stderr.lastIndexOf("{"), stderr.lastIndexOf("}") + 1));
}
