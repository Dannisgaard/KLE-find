<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { getUpdateStatus, startUpdate } from '../api/admin'
import { ApiError, request } from '../api/http'
import type { UpdateStatus } from '../types'

const online = ref<boolean | null>(null)
const status = ref<UpdateStatus | null>(null)
const message = ref('')
const busy = ref(false)

async function refresh(): Promise<void> {
  try {
    await request<{ status: string }>('/health')
    online.value = true
    status.value = await getUpdateStatus()
  } catch (error) {
    online.value = false
    message.value = error instanceof ApiError ? error.message : 'Kunne ikke hente status'
  }
}

async function update(force: boolean): Promise<void> {
  busy.value = true
  message.value = ''
  try {
    await startUpdate(force)
    await refresh()
  } catch (error) {
    message.value = error instanceof ApiError ? error.message : 'Opdateringen kunne ikke startes'
  } finally {
    busy.value = false
  }
}

onMounted(refresh)
</script>

<template>
  <div class="status-bar">
    <span
      class="status-bar__dot"
      :class="{ 'status-bar__dot--ok': online === true, 'status-bar__dot--down': online === false }"
      aria-hidden="true"
    />
    <span>{{ online === null ? 'Forbinder…' : online ? 'Online' : 'Offline' }}</span>

    <span v-if="status?.running">KLE indlæses…</span>
    <span v-else-if="status?.latest_version">
      KLE-udgave {{ status.latest_version.publication_date ?? 'ukendt' }}
      <template v-if="status.latest_version.topic_count">· {{ status.latest_version.topic_count }} emner</template>
    </span>
    <span v-else>Ingen KLE-data indlæst</span>

    <span v-if="message" class="error">{{ message }}</span>

    <span class="status-bar__spacer" />
    <button class="btn" :disabled="busy || status?.running" @click="update(false)">Opdater KLE</button>
    <button class="btn" :disabled="busy || status?.running" title="Indlæs også ved uændret udgave" @click="update(true)">
      Opdater
    </button>
  </div>
</template>
