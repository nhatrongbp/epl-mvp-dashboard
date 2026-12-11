package com.nhatrongbp.eplmvp.data.api

import kotlinx.coroutines.test.runTest
import okhttp3.mockwebserver.MockResponse
import okhttp3.mockwebserver.MockWebServer
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test
import java.io.IOException

class MonterosaApiTest {
    private lateinit var server: MockWebServer

    @Before
    fun setUp() {
        server = MockWebServer()
        server.start()
    }

    @After
    fun tearDown() {
        server.shutdown()
    }

    @Test
    fun `parses listing events and numeric opta ids`() = runTest {
        server.enqueue(
            MockResponse().setBody(
                """
                {
                  "events": [
                    {
                      "id": "77ee6b70-23ce-4c73-9ca5-1f2f29338155",
                      "name": "MOTM: Aston Villa vs Newcastle United",
                      "start_at_iso": "2025-08-16T13:25:17Z",
                      "custom_fields": {"all": {"optaId": 2561896}}
                    },
                    {
                      "name": "Some other event",
                      "custom_fields": {"all": {"optaId": "2645195"}}
                    }
                  ]
                }
                """.trimIndent(),
            ),
        )

        val events = api().fetchListings()

        assertEquals(2, events.size)
        assertEquals(
            "77ee6b70-23ce-4c73-9ca5-1f2f29338155",
            events[0].configId,
        )
        assertEquals("2561896", events[0].optaId)
        assertEquals("MOTM: Aston Villa vs Newcastle United", events[0].name)
        assertEquals("2025-08-16T13:25:17Z", events[0].startAtIso)
        assertEquals(null, events[1].configId)
        assertEquals("2645195", events[1].optaId)
    }

    @Test
    fun `parses timeline options results and team fields`() = runTest {
        server.enqueue(
            MockResponse().setBody(
                """
                {
                  "config": {"name": "MOTM: Arsenal vs Chelsea"},
                  "timeline": [
                    {
                      "custom_fields": {"all": {"teamA": "Arsenal", "teamB": "Chelsea"}},
                      "data": {
                        "options": {
                          "all": [
                            {
                              "text": "Bukayo Saka",
                              "playerId": "123",
                              "imageUrl": "https://example.com/saka.png",
                              "statImageUrl": "https://example.com/saka-stat.png"
                            },
                            {"text": "Cole Palmer"}
                          ]
                        },
                        "results": [
                          {"votes": 60, "percentage": 60},
                          {"votes": 40, "percentage": 40}
                        ]
                      }
                    }
                  ]
                }
                """.trimIndent(),
            ),
        )

        val detail = api().fetchHistory("config-id")

        assertEquals("MOTM: Arsenal vs Chelsea", detail.name)
        assertEquals("Arsenal", detail.teamA)
        assertEquals("Chelsea", detail.teamB)
        assertEquals(listOf("Bukayo Saka", "Cole Palmer"), detail.options.map { it.text })
        assertEquals("123", detail.options[0].playerId)
        assertEquals("https://example.com/saka.png", detail.options[0].imageUrl)
        assertEquals("https://example.com/saka-stat.png", detail.options[0].statImageUrl)
        assertEquals(null, detail.options[1].playerId)
        assertEquals(listOf(60L, 40L), detail.results.map { it.votes })
        assertEquals(listOf(60.0, 40.0), detail.results.map { it.percentage })
    }

    @Test
    fun `http errors surface as IO exceptions`() = runTest {
        server.enqueue(MockResponse().setResponseCode(503))

        val failure = runCatching { api().fetchListings() }.exceptionOrNull()

        assertTrue(failure is IOException)
    }

    @Test
    fun `malformed json surfaces as an IO exception`() = runTest {
        server.enqueue(MockResponse().setBody("not json"))

        val failure = runCatching { api().fetchHistory("config-id") }.exceptionOrNull()

        assertTrue(failure is IOException)
    }

    private fun api() = MonterosaApi(
        listingsUrl = server.url("/listings.json").toString(),
        historyUrl = { id ->
            server.url("/events/${id.take(2)}/$id/history.json").toString()
        },
    )
}
