package com.nhatrongbp.eplmvp.ui.nav

import androidx.annotation.StringRes
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.padding
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.DateRange
import androidx.compose.material.icons.filled.Person
import androidx.compose.material.icons.filled.Settings
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.NavigationBarItemDefaults
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.material3.TopAppBar
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.unit.dp
import androidx.lifecycle.viewmodel.compose.viewModel
import androidx.navigation.NavGraph.Companion.findStartDestination
import androidx.navigation.compose.NavHost
import androidx.navigation.compose.composable
import androidx.navigation.compose.currentBackStackEntryAsState
import androidx.navigation.compose.rememberNavController
import com.nhatrongbp.eplmvp.R
import com.nhatrongbp.eplmvp.di.AppContainer
import com.nhatrongbp.eplmvp.ui.components.AppMark
import com.nhatrongbp.eplmvp.ui.dashboard.DashboardViewModel
import com.nhatrongbp.eplmvp.ui.data.DataScreen
import com.nhatrongbp.eplmvp.ui.matches.MatchesScreen
import com.nhatrongbp.eplmvp.ui.players.PlayersRoute

private object Routes {
    const val PLAYERS = "players"
    const val MATCHES = "matches"
    const val DATA = "data"
}

private data class TopLevelDestination(
    val route: String,
    @param:StringRes val labelRes: Int,
    val icon: ImageVector,
)

private val destinations = listOf(
    TopLevelDestination(Routes.PLAYERS, R.string.tab_players, Icons.Filled.Person),
    TopLevelDestination(Routes.MATCHES, R.string.tab_matches, Icons.Filled.DateRange),
    TopLevelDestination(Routes.DATA, R.string.tab_data, Icons.Filled.Settings),
)

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun MVPApp(container: AppContainer) {
    val navController = rememberNavController()
    val backStackEntry by navController.currentBackStackEntryAsState()
    val currentRoute = backStackEntry?.destination?.route
    val currentDestination =
        destinations.firstOrNull { it.route == currentRoute } ?: destinations.first()

    val dashboardFactory = remember(container) {
        DashboardViewModel.factory(container.matchRepository)
    }
    val dashboardViewModel: DashboardViewModel = viewModel(factory = dashboardFactory)

    val navigateToTab: (String) -> Unit = { route ->
        navController.navigate(route) {
            popUpTo(navController.graph.findStartDestination().id) {
                saveState = true
            }
            launchSingleTop = true
            restoreState = true
        }
    }

    Scaffold(
        containerColor = MaterialTheme.colorScheme.background,
        topBar = {
            TopAppBar(
                title = {
                    Column(verticalArrangement = Arrangement.spacedBy(1.dp)) {
                        Text(
                            text = stringResource(R.string.app_name),
                            style = MaterialTheme.typography.titleLarge,
                        )
                        Text(
                            text = stringResource(currentDestination.labelRes),
                            style = MaterialTheme.typography.labelMedium,
                            color = MaterialTheme.colorScheme.primary,
                        )
                    }
                },
                navigationIcon = {
                    AppMark(size = 34.dp)
                },
                colors = TopAppBarDefaults.topAppBarColors(
                    containerColor = MaterialTheme.colorScheme.background,
                ),
            )
        },
        bottomBar = {
            NavigationBar(
                containerColor = MaterialTheme.colorScheme.surfaceContainer,
            ) {
                destinations.forEach { destination ->
                    val selected = currentRoute == destination.route
                    NavigationBarItem(
                        selected = selected,
                        onClick = {
                            if (!selected) {
                                navigateToTab(destination.route)
                            }
                        },
                        icon = {
                            Icon(
                                imageVector = destination.icon,
                                contentDescription = stringResource(R.string.content_tab_icon),
                            )
                        },
                        label = {
                            Text(stringResource(destination.labelRes))
                        },
                        colors = NavigationBarItemDefaults.colors(
                            indicatorColor = MaterialTheme.colorScheme.primaryContainer,
                            selectedIconColor = MaterialTheme.colorScheme.onPrimaryContainer,
                            selectedTextColor = MaterialTheme.colorScheme.primary,
                        ),
                    )
                }
            }
        },
    ) { innerPadding ->
        NavHost(
            navController = navController,
            startDestination = Routes.PLAYERS,
            modifier = Modifier.padding(innerPadding),
        ) {
            composable(Routes.PLAYERS) {
                PlayersRoute(
                    viewModel = dashboardViewModel,
                    onOpenData = { navigateToTab(Routes.DATA) },
                )
            }
            composable(Routes.MATCHES) {
                MatchesScreen()
            }
            composable(Routes.DATA) {
                DataScreen()
            }
        }
    }
}
