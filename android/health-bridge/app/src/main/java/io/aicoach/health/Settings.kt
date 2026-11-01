package io.aicoach.health

import java.net.URI
import java.net.URISyntaxException

object Settings {
    fun endpoint(input: String): String {
        val uri = try { URI(input.trim()) } catch (_error: URISyntaxException) {
            throw IllegalArgumentException("Invalid private HTTPS endpoint.")
        }
        require(uri.scheme == "https" && uri.host?.endsWith(".ts.net") == true &&
            uri.userInfo == null && uri.query == null && uri.fragment == null &&
            uri.port in listOf(-1, 443) && uri.path.trimEnd('/') == "/coach-health") {
            "Use your private HTTPS Tailscale URL ending in /coach-health."
        }
        return uri.toASCIIString().trimEnd('/')
    }

    fun pairingCode(input: String): String {
        val code = input.filterNot { it.isWhitespace() || it == '-' }.uppercase()
        require(code.matches(Regex("[A-HJ-NP-Z2-9]{8}"))) { "Enter the eight-character local pairing code." }
        return code
    }
}
