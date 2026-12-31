// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Leo Song

const withTag = (name: string) => (name.includes(':') ? name : `${name}:latest`);

/** The installed model a name means, as Ollama lists it: "llava" is "llava:latest". */
export function installedModel(installed: string[], name: string): string | undefined {
  return installed.find((model) => withTag(model) === withTag(name));
}
