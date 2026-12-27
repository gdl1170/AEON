/**
 * Text colour for a series colour given as a hex/rgb string.
 * Mixing with the theme ink lightens it on the dark theme and darkens it on
 * the light one, so a 500-shade accent keeps 4.5:1 on both grounds.
 */
export const readable = (color: string): string => `color-mix(in srgb, ${color} 55%, rgb(var(--ink)))`;
