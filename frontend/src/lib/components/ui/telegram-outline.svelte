<script lang="ts">
  let { size = 16 }: { size?: number } = $props();
</script>

<svg
  xmlns="http://www.w3.org/2000/svg"
  width={size}
  height={size}
  viewBox="0 0 24 24"
  fill="none"
  stroke="currentColor"
  stroke-width="1.8"
  stroke-linecap="round"
  stroke-linejoin="round"
  aria-hidden="true"
>
  <path d="m21.5 3.8-18.8 7.3 5.2 1.8 2.2 6.4 3.1-3.3 4.9 3.6 3.4-15.8Z" />
  <path d="m7.9 12.9 9.8-5.5-7.3 7.5-.3 4.4m.3-4.4 2.8 1.1" />
</svg>
