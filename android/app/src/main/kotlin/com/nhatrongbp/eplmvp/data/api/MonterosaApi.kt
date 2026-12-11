package com.nhatrongbp.eplmvp.data.api

import kotlinx.coroutines.suspendCancellableCoroutine
import kotlinx.serialization.SerializationException
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.doubleOrNull
import kotlinx.serialization.json.longOrNull
import okhttp3.Call
import okhttp3.Callback
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.Response
import java.io.IOException
import java.util.concurrent.TimeUnit
import kotlin.coroutines.resume
import kotlin.coroutines.resumeWithException

/**
 * Monterosa CDN client. Endpoints are public and unauthenticated; the same
 * URL layout is used by the desktop `fetch_data.py`.
 */
class MonterosaApi(
    private val client: OkHttpClient = defaultHttpClient(),
    private val listingsUrl: String = DEFAULT_LISTINGS_URL,
    private val historyUrl: (String) -> String = ::defaultHistoryUrl,
    private val json: Json = defaultJson(),
) : MonterosaClient {

    override suspend fun fetchListings(): List<ListingEvent> {
        val root = requestJson(listingsUrl)
        val events = (root as? JsonObject)?.get("events") as? JsonArray ?: return emptyList()
        return events.mapNotNull(::parseListing)
    }

    override suspend fun fetchHistory(configId: String): HistoryDetail {
        val root = requestJson(historyUrl(configId))
        val config = (root as? JsonObject)?.get("config") as? JsonObject
        val timeline = ((root as? JsonObject)?.get("timeline") as? JsonArray)
            ?.firstOrNull() as? JsonObject
        val data = timeline?.get("data") as? JsonObject
        val customFields = (timeline?.get("custom_fields") as? JsonObject)
            ?.get("all") as? JsonObject

        val options = ((data?.get("options") as? JsonObject)?.get("all") as? JsonArray)
            .asArray()
            .mapNotNull { element ->
                val option = element as? JsonObject ?: return@mapNotNull null
                val text = option.stringOrNull("text") ?: return@mapNotNull null
                HistoryOption(
                    text = text,
                    playerId = option.stringOrNull("playerId"),
                    imageUrl = option.stringOrNull("imageUrl"),
                    statImageUrl = option.stringOrNull("statImageUrl"),
                )
            }

        val results = (data?.get("results") as? JsonArray)
            .asArray()
            .mapNotNull { element ->
                val result = element as? JsonObject ?: return@mapNotNull null
                val votes = result.primitive("votes")?.longOrNull
                    ?: return@mapNotNull null
                val percentage = result.primitive("percentage")?.doubleOrNull
                    ?: return@mapNotNull null
                PollResult(votes = votes, percentage = percentage)
            }

        return HistoryDetail(
            name = config?.stringOrNull("name"),
            teamA = customFields?.stringOrNull("teamA"),
            teamB = customFields?.stringOrNull("teamB"),
            options = options,
            results = results,
        )
    }

    private fun parseListing(element: JsonElement): ListingEvent? {
        val event = element as? JsonObject ?: return null
        val customFields = (event["custom_fields"] as? JsonObject)
            ?.get("all") as? JsonObject

        return ListingEvent(
            configId = event.stringOrNull("id"),
            name = event.stringOrNull("name").orEmpty(),
            startAtIso = event.stringOrNull("start_at_iso"),
            optaId = customFields?.primitive("optaId")?.contentOrNull,
        )
    }

    private suspend fun requestJson(url: String): JsonElement {
        val request = Request.Builder()
            .url(url)
            .get()
            .build()
        val response = client.newCall(request).await()
        response.use { result ->
            if (!result.isSuccessful) {
                throw IOException("HTTP ${result.code} for $url")
            }
            val body = result.body?.string()
                ?: throw IOException("Empty response for $url")
            return try {
                json.parseToJsonElement(body)
            } catch (e: SerializationException) {
                throw IOException("Invalid JSON from $url", e)
            } catch (e: IllegalArgumentException) {
                throw IOException("Invalid JSON from $url", e)
            }
        }
    }

    private fun JsonObject.primitive(name: String): JsonPrimitive? =
        get(name) as? JsonPrimitive

    private fun JsonObject.stringOrNull(name: String): String? =
        primitive(name)?.contentOrNull

    private fun JsonElement?.asArray(): List<JsonElement> =
        (this as? JsonArray)?.toList().orEmpty()

    private suspend fun Call.await(): Response = suspendCancellableCoroutine { cont ->
        cont.invokeOnCancellation { cancel() }
        enqueue(object : Callback {
            override fun onFailure(call: Call, e: IOException) {
                if (!cont.isCancelled) cont.resumeWithException(e)
            }

            override fun onResponse(call: Call, response: Response) {
                cont.resume(response) { _, _, _ -> response.close() }
            }
        })
    }

    companion object {
        const val DEFAULT_LISTINGS_URL =
            "https://cdn.monterosa.cloud/projects/0e/0ece2d8f-52d8-4b3d-a409-36bac21f2280/listings.json"

        private const val HISTORY_BASE =
            "https://cdn.monterosa.cloud/events"

        private const val USER_AGENT = "MVP-Predictor-Android"

        fun defaultHistoryUrl(configId: String): String {
            val prefix = configId.take(2)
            return "$HISTORY_BASE/$prefix/$configId/history.json"
        }

        fun defaultJson(): Json = Json {
            ignoreUnknownKeys = true
            coerceInputValues = true
        }

        fun defaultHttpClient(): OkHttpClient = OkHttpClient.Builder()
            .connectTimeout(10, TimeUnit.SECONDS)
            .readTimeout(10, TimeUnit.SECONDS)
            .writeTimeout(10, TimeUnit.SECONDS)
            .addInterceptor { chain ->
                val request = chain.request().newBuilder()
                    .header("User-Agent", USER_AGENT)
                    .header("Accept", "application/json,text/plain,*/*")
                    .header("Cache-Control", "no-cache")
                    .build()
                chain.proceed(request)
            }
            .build()
    }
}
