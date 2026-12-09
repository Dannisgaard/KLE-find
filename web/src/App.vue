<script setup lang="ts">
import { ref } from 'vue'
import SearchPanel from './components/SearchPanel.vue'
import BrowsePanel from './components/BrowsePanel.vue'
import FacetPanel from './components/FacetPanel.vue'
import SuggestPanel from './components/SuggestPanel.vue'
import ChatBox from './components/ChatBox.vue'
import KleDetail from './components/KleDetail.vue'
import StatusBar from './components/StatusBar.vue'
import type { ChatContext, Selection } from './types'

// One page. The tabs switch the left column; the detail panel always shows the selected element.
const tabs = [
  { id: 'suggest', label: 'Forslag' },
  { id: 'search', label: 'Søg' },
  { id: 'browse', label: 'Gennemse' },
  { id: 'facets', label: 'Handlingsfaceter' },
] as const

type TabId = (typeof tabs)[number]['id']

const activeTab = ref<TabId>('suggest')
const selection = ref<Selection | null>(null)
// Set when a suggestion comes back. The chat box appears then and stays for that case.
const chatContext = ref<ChatContext | null>(null)

// Served from web/public. A string binding, so Vite does not try to resolve a file that may not exist yet.
const logoUrl = '/logo.svg'

// Back to the start: the Forslag tab, nothing selected, no chat, and an empty suggestion panel.
const homeKey = ref(0)
function goHome(): void {
  activeTab.value = 'suggest'
  selection.value = null
  chatContext.value = null
  homeKey.value += 1
}
</script>

<template>
  <header class="site-header">
    <a href="/" class="site-header__home" aria-label="Til start" @click.prevent="goHome">
      <img class="site-header__logo" :src="logoUrl" alt="Odense Kommune" />
    </a>
    <div class="site-header__center">
      <h1 class="site-header__title">KLE-Find</h1>
      <div class="site-header__tagline">Find det rette KLE-nummer</div>
    </div>
    <span class="site-header__spacer" />
  </header>

  <nav class="site-navbar" aria-label="Hovedmenu">
    <button
      v-for="tab in tabs"
      :key="tab.id"
      class="site-navbar__link"
      :class="{ active: activeTab === tab.id }"
      @click="activeTab = tab.id"
    >
      {{ tab.label }}
    </button>
  </nav>

  <StatusBar />

  <main class="layout">
    <div>
      <SearchPanel v-if="activeTab === 'search'" @select="selection = $event" />
      <BrowsePanel v-else-if="activeTab === 'browse'" @select="selection = $event" />
      <FacetPanel v-else-if="activeTab === 'facets'" @select="selection = $event" />
      <SuggestPanel v-else :key="homeKey" @select="selection = $event" @result="chatContext = $event" />
    </div>
    <KleDetail :selection="selection" @select="selection = $event" />
  </main>

  <ChatBox :context="chatContext" @select="selection = $event" />
</template>
