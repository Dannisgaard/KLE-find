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
  { id: 'search', label: 'Søg', ready: true },
  { id: 'suggest', label: 'Forslag', ready: true },
  { id: 'browse', label: 'Gennemse', ready: true },
  { id: 'facets', label: 'Facetter', ready: true },
] as const

type TabId = (typeof tabs)[number]['id']

const activeTab = ref<TabId>('search')
const selection = ref<Selection | null>(null)
// Set when a suggestion comes back. The chat box appears then and stays for that case.
const chatContext = ref<ChatContext | null>(null)

// Served from web/public. A string binding, so Vite does not try to resolve a file that may not exist yet.
const logoUrl = '/logo.svg'
</script>

<template>
  <header class="site-header">
    <img class="site-header__logo" :src="logoUrl" alt="Odense Kommune" />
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
      <SuggestPanel v-else-if="activeTab === 'suggest'" @select="selection = $event" @result="chatContext = $event" />
      <section v-else class="panel">
        <p class="muted">Kommer i et senere trin.</p>
      </section>
    </div>
    <KleDetail :selection="selection" @select="selection = $event" />
  </main>

  <ChatBox :context="chatContext" @select="selection = $event" />
</template>
