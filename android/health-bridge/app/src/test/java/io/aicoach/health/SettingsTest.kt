package io.aicoach.health

import org.junit.Assert.assertEquals
import org.junit.Assert.assertThrows
import org.junit.Test

class SettingsTest {
    @Test fun privateHttpsEndpoint() {
        assertEquals("https://example.tail123.ts.net/coach-health",
            Settings.endpoint(" https://example.tail123.ts.net/coach-health/ "))
    }
    @Test fun rejectUnsafeEndpoints() {
        listOf("http://example.ts.net/coach-health", "https://public.example/coach-health",
            "https://secret@example.ts.net/coach-health", "https://example.ts.net/coach-health?token=x",
            "https://example.ts.net:8080/coach-health", "https://example.ts.net/elsewhere").forEach {
            assertThrows(IllegalArgumentException::class.java) { Settings.endpoint(it) }
        }
    }
    @Test fun normalizePairingCode() {
        assertEquals("ABCD2345", Settings.pairingCode("abcd-2345"))
        assertThrows(IllegalArgumentException::class.java) { Settings.pairingCode("token") }
    }
}
