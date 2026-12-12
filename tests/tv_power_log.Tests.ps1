BeforeAll {
    $scriptPath = Join-Path $PSScriptRoot '..\tv_power_log.ps1'
    $tokens = $null
    $errors = $null
    $ast = [System.Management.Automation.Language.Parser]::ParseFile($scriptPath, [ref]$tokens, [ref]$errors)
    if ($errors) { throw $errors }
    $functions = $ast.FindAll({
        param($node)
        $node -is [System.Management.Automation.Language.FunctionDefinitionAst] -and
            $node.Name -in @('Invoke-Adb', 'Get-TvState', 'Get-TvApp', 'Write-Log', 'Write-AppLog')
    }, $true)
    foreach ($function in $functions) {
        . ([scriptblock]::Create($function.Extent.Text))
    }
    $loop = $ast.Find({
        param($node)
        $node -is [System.Management.Automation.Language.WhileStatementAst]
    }, $true)
    $pollLoop = [scriptblock]::Create($loop.Extent.Text)
    $Target = '192.168.5.88:5555'
}

Describe 'App change logging' {
    It 'records changes, unavailable focus, and off without repeated entries' {
        $script:index = 0
        $script:loggedApps = @()
        $script:states = @('ON', 'ON', 'ON', 'ON', 'OFF', 'OFF')
        $script:apps = @('com.example.one', 'com.example.one', 'com.example.two', $null)
        Mock Get-TvState { $script:states[$script:index] }
        Mock Get-TvApp { $script:apps[$script:index] }
        Mock Write-Log {}
        Mock Write-AppLog { param($App) $script:loggedApps += $App }
        Mock Write-Warning {}
        Mock Start-Sleep {
            $script:index++
            if ($script:index -eq $script:states.Count) { throw 'End polling test' }
        }

        $last = $null
        $lastApp = $null
        { & $pollLoop } | Should -Throw '*End polling test*'
        $script:loggedApps | Should -Be @('com.example.one', 'com.example.two', 'UNKNOWN', 'OFF')
        Should -Invoke Write-Warning -Times 1 -Exactly
    }
}

Describe 'Get-TvApp' {
    It 'extracts the foreground package from the focused window' {
        Mock Invoke-Adb {
            '  mCurrentFocus=Window{27d3b22 u0 com.netflix.ninja/com.netflix.ninja.MainActivity}'
        }
        Get-TvApp | Should -BeExactly 'com.netflix.ninja'
    }

    It 'does not treat a focused app as the current window when focus is unavailable' {
        Mock Invoke-Adb {
            "mCurrentFocus=null`nmFocusedApp=ActivityRecord{abc u0 com.example/.MainActivity t1}"
        }
        Get-TvApp | Should -BeNullOrEmpty
    }

    It 'returns no app when ADB returns an error' {
        Mock Invoke-Adb { 'error: device offline' }
        Get-TvApp | Should -BeNullOrEmpty
    }
}
