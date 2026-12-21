#nullable enable
using System;
using System.Collections.Generic;
using System.Linq;
using System.Net;
using System.Net.Http;
using System.Text;
using System.Text.Json;
using System.Threading;
using System.Threading.Tasks;
using OpenBridge.Core.Anchors;
using OpenBridge.Core.Client;
using OpenBridge.Core.Controls;
using OpenBridge.Core.Hud;
using OpenBridge.Core.Interactions;
using OpenBridge.Core.Invariants;
using OpenBridge.Core.Models;
using OpenBridge.Core.Tier;
using Xunit;

namespace OpenBridge.Core.Tests
{
    public sealed class SpatialCoreTests
    {
        [Fact]
        public void SnapshotJson_DeserializesMultiPcCrowPanelAndLight()
        {
            const string json = @"{
              ""ts"": ""2026-12-18T00:15:00Z"",
              ""privacy_redacted"": false,
              ""graph"": {
                ""devices"": [
                  {
                    ""key"": ""pc:ryzen-local"",
                    ""label"": ""Workstation PC1"",
                    ""category"": ""computer"",
                    ""identifier_kinds"": [""hostname"", ""mac""],
                    ""possibly_same_as"": []
                  },
                  {
                    ""key"": ""crowpanel:desk-43"",
                    ""label"": ""CrowPanel 4.3"",
                    ""category"": ""crowpanel"",
                    ""identifier_kinds"": [""serial"", ""ip""],
                    ""possibly_same_as"": []
                  },
                  {
                    ""key"": ""esphome:desk-light"",
                    ""label"": ""Desk Lamp"",
                    ""category"": ""esphome"",
                    ""identifier_kinds"": [""mdns"", ""mac""],
                    ""possibly_same_as"": []
                  }
                ],
                ""links"": [
                  {
                    ""parent"": ""pc:ryzen-local"",
                    ""child"": ""crowpanel:desk-43"",
                    ""transport"": ""USB_SERIAL"",
                    ""source"": ""crowpanel_adapter"",
                    ""grants"": [""read"", ""control""]
                  }
                ],
                ""possible_duplicates"": []
              },
              ""capabilities"": [
                {
                  ""capability_id"": ""esphome:desk-light:esphome_light"",
                  ""device_key"": ""esphome:desk-light"",
                  ""name"": ""esphome_light"",
                  ""transport"": ""LAN"",
                  ""discovered"": true,
                  ""observed"": true,
                  ""readable"": true,
                  ""controllable"": true,
                  ""reversible"": true,
                  ""verified"": ""REAL_HARDWARE_VERIFIED"",
                  ""reversibility"": ""EXACT"",
                  ""operations"": [""light_toggle"", ""light_brightness""],
                  ""pending_undo"": false
                }
              ],
              ""anchors"": [
                {
                  ""anchor_id"": ""anc-001"",
                  ""device_key"": ""crowpanel:desk-43"",
                  ""label"": ""CrowPanel 4.3"",
                  ""category"": ""crowpanel"",
                  ""identifier_kinds"": [""serial""],
                  ""model_archetype"": ""control_panel"",
                  ""position"": [0.4, 1.1, -0.8],
                  ""rotation"": [0.0, 0.0, 0.0, 1.0],
                  ""local_bounds"": [0.12, 0.08, 0.02],
                  ""room_id"": ""workshop""
                }
              ],
              ""director"": {
                ""act"": ""ACT_4_DIGITAL_TWIN_CROWPANEL"",
                ""act_index"": 4,
                ""total_acts"": 5,
                ""privacy_mode"": false
              },
              ""multi_pc"": {
                ""count"": 2,
                ""online_count"": 2,
                ""local_pc"": { ""device_key"": ""pc:ryzen-local"", ""label"": ""PC1"", ""role"": ""local"", ""online"": true, ""cpu_percent"": 22.5 },
                ""remote_pcs"": [
                  { ""device_key"": ""pc:remote-win"", ""label"": ""PC2"", ""role"": ""remote"", ""online"": true, ""cpu_percent"": 41.0 }
                ]
              },
              ""windows_bridge"": {
                ""connected"": true,
                ""reachable"": true,
                ""device_key"": ""pc:remote-win"",
                ""methods"": [""sysinfo"", ""displays""]
              },
              ""crowpanel_status"": {
                ""connected"": true,
                ""reachable"": true,
                ""device_key"": ""crowpanel:desk-43"",
                ""active_page"": ""main"",
                ""brightness"": 80,
                ""tile_count"": 2,
                ""tiles"": [
                  { ""id"": ""t1"", ""label"": ""Desk Lamp"", ""kind"": ""toggle"", ""state"": ""on"" }
                ]
              },
              ""audio_status"": {
                ""streaming"": true,
                ""muted"": false,
                ""volume"": 65,
                ""device_key"": ""pc:ryzen-local""
              }
            }";

            SpatialSnapshot? snapshot = JsonSerializer.Deserialize<SpatialSnapshot>(json, SpatialJsonOptions.Default);

            Assert.NotNull(snapshot);
            Assert.NotNull(snapshot!.Graph);
            Assert.Equal(3, snapshot.Graph!.Devices.Count);
            Assert.Single(snapshot.Capabilities);
            Assert.True(CapabilityGuards.CanControl(snapshot.Capabilities[0]));
            Assert.Equal(2, snapshot.MultiPc!.Count);
            Assert.Single(snapshot.MultiPc.RemotePcs);
            Assert.True(snapshot.WindowsBridge!.Connected);
            Assert.True(snapshot.CrowPanelStatus!.Connected);
            Assert.Single(snapshot.CrowPanelStatus.Tiles);
            Assert.Equal(65, snapshot.AudioStatus!.Volume);
            Assert.Equal("ACT_4_DIGITAL_TWIN_CROWPANEL", snapshot.Director!.Act);
        }

        [Theory]
        [InlineData("BLOCKED")]
        [InlineData("UNSUPPORTED")]
        [InlineData("NOT_SUPPORTED")]
        public void CapabilityGuards_NeverInferUpward_BlocksUnavailableStatuses(string unavailableStatus)
        {
            var cap = new CapabilityDescriptor
            {
                CapabilityId = "dev:media_control",
                DeviceKey = "dev",
                Name = "media_control",
                Controllable = true,
                Reversible = true,
                Verified = unavailableStatus,
                Reversibility = "EXACT",
                Operations = new List<string> { "media_set" }
            };

            Assert.False(CapabilityGuards.CanControl(cap));
            Assert.False(CapabilityGuards.CanUndo(cap));
        }

        [Fact]
        public void CapabilityGuards_RequiresOperationsAndPendingUndoLockForEsphomeLight()
        {
            var emptyOps = new CapabilityDescriptor
            {
                CapabilityId = "esphome:light1:esphome_light",
                DeviceKey = "esphome:light1",
                Name = "esphome_light",
                Controllable = true,
                Reversible = true,
                Verified = "REAL_HARDWARE_VERIFIED",
                Reversibility = "EXACT",
                Operations = new List<string>()
            };
            Assert.False(CapabilityGuards.CanControl(emptyOps));

            var lightCap = new CapabilityDescriptor
            {
                CapabilityId = "esphome:light1:esphome_light",
                DeviceKey = "esphome:light1",
                Name = "esphome_light",
                Controllable = true,
                Reversible = true,
                Verified = "REAL_HARDWARE_VERIFIED",
                Reversibility = "EXACT",
                Operations = new List<string> { "esphome_light_toggle" }
            };

            var undoGuard = new PendingUndoGuard();
            string lockKey = CapabilityGuards.LockKeyFor(lightCap);

            Assert.True(CapabilityGuards.CanControl(lightCap));
            Assert.True(CapabilityGuards.CanUndo(lightCap));
            Assert.True(CapabilityGuards.CanDispatchMutation(lightCap, undoGuard, nowSeconds: 10.0));

            Assert.True(undoGuard.TryAcquire(lockKey, "tx-light-42", nowSeconds: 10.0, timeoutSeconds: 15.0));
            Assert.False(undoGuard.TryAcquire(lockKey, "tx-light-43", nowSeconds: 11.0, timeoutSeconds: 15.0));
            Assert.False(CapabilityGuards.CanDispatchMutation(lightCap, undoGuard, nowSeconds: 12.0));
            Assert.True(CapabilityGuards.CanTriggerPendingUndo(lightCap, undoGuard, nowSeconds: 12.0));

            Assert.True(undoGuard.Release(lockKey, "tx-light-42"));
            Assert.True(CapabilityGuards.CanDispatchMutation(lightCap, undoGuard, nowSeconds: 13.0));
        }

        [Fact]
        public void AnchorResolver_ExactFallbackAndStrictConflictGuard()
        {
            var graph = new SpatialGraph
            {
                Devices = new List<SpatialDevice>
                {
                    new SpatialDevice
                    {
                        Key = "dev:exact",
                        Label = "Exact Panel",
                        IdentifierKinds = new List<string> { "serial" }
                    },
                    new SpatialDevice
                    {
                        Key = "dev:rotated-new",
                        Label = "Desk Light",
                        IdentifierKinds = new List<string> { "mdns", "mac" }
                    },
                    new SpatialDevice
                    {
                        Key = "dev:conflict-a",
                        Label = "Living TV",
                        IdentifierKinds = new List<string> { "ssdp" },
                        PossiblySameAs = new List<string> { "dev:conflict-b" }
                    },
                    new SpatialDevice
                    {
                        Key = "dev:conflict-b",
                        Label = "Living TV Cast",
                        IdentifierKinds = new List<string> { "mdns" }
                    }
                }
            };

            var anchors = new List<SpatialAnchorRecord>
            {
                new SpatialAnchorRecord
                {
                    AnchorId = "anc-1",
                    DeviceKey = "dev:exact",
                    Label = "Exact Panel",
                    IdentifierKinds = new List<string> { "serial" }
                },
                new SpatialAnchorRecord
                {
                    AnchorId = "anc-2",
                    DeviceKey = "dev:rotated-old",
                    Label = "Desk Light",
                    IdentifierKinds = new List<string> { "mac" }
                },
                new SpatialAnchorRecord
                {
                    AnchorId = "anc-3",
                    DeviceKey = "dev:tv-old",
                    Label = "Living TV",
                    IdentifierKinds = new List<string> { "ssdp" }
                }
            };

            IReadOnlyList<AnchorResolutionResult> resolved = AnchorResolver.ResolveAnchors(anchors, graph);

            Assert.Equal(3, resolved.Count);

            // Exact match
            Assert.True(resolved[0].Resolved);
            Assert.Equal(AnchorResolutionStatus.Exact, resolved[0].ResolutionStatus);
            Assert.Equal("dev:exact", resolved[0].ResolvedDeviceKey);
            Assert.False(resolved[0].Rotated);

            // Fallback label + identifier_kinds intersection
            Assert.True(resolved[1].Resolved);
            Assert.Equal(AnchorResolutionStatus.FallbackLabelKind, resolved[1].ResolutionStatus);
            Assert.Equal("dev:rotated-new", resolved[1].ResolvedDeviceKey);
            Assert.True(resolved[1].Rotated);

            // Strict possibly_same_as conflict guard -> NEVER rebinds/merges
            Assert.False(resolved[2].Resolved);
            Assert.Equal(AnchorResolutionStatus.Conflict, resolved[2].ResolutionStatus);
            Assert.True(resolved[2].HasConflict);
            Assert.Contains("dev:conflict-a", resolved[2].ConflictKeys);
            Assert.Contains("dev:conflict-b", resolved[2].ConflictKeys);
        }

        [Fact]
        public void GazeIntentDetector_EnforcesHysteresisDwellAndPin()
        {
            var detector = new GazeIntentDetector();
            var origin = new Vec3(0, 0, 0);
            var forward = new Vec3(0, 0, 1);

            static Vec3 PosAtDegrees(double deg)
            {
                double rad = deg * Math.PI / 180.0;
                return new Vec3(Math.Sin(rad), 0.0, Math.Cos(rad));
            }

            // 11 deg is outside 10 deg enter cone -> stays Idle
            var targets11 = new[] { new GazeTarget("pc:1", PosAtDegrees(11.0)) };
            Assert.Equal(GazeIntentState.Idle, detector.Update(origin, forward, targets11, 0.30));

            // 8 deg is inside 10 deg enter cone -> Hovering, then Focused at >= 0.22s
            var targets8 = new[] { new GazeTarget("pc:1", PosAtDegrees(8.0)) };
            Assert.Equal(GazeIntentState.Hovering, detector.Update(origin, forward, targets8, 0.10));
            Assert.Equal(GazeIntentState.Focused, detector.Update(origin, forward, targets8, 0.13));
            Assert.Equal("pc:1", detector.FocusedDeviceKey);

            // Hysteresis: 12 deg is between 10 deg and 14 deg -> stays Focused
            var targets12 = new[] { new GazeTarget("pc:1", PosAtDegrees(12.0)) };
            Assert.Equal(GazeIntentState.Focused, detector.Update(origin, forward, targets12, 1.0));
            Assert.Equal("pc:1", detector.FocusedDeviceKey);

            // 16 deg is outside 14 deg exit cone -> Exiting until dwell_out >= 0.45s
            var targets16 = new[] { new GazeTarget("pc:1", PosAtDegrees(16.0)) };
            Assert.Equal(GazeIntentState.Exiting, detector.Update(origin, forward, targets16, 0.20));
            Assert.Equal(GazeIntentState.Idle, detector.Update(origin, forward, targets16, 0.26));
            Assert.Null(detector.FocusedDeviceKey);

            // Pin locks focus regardless of gaze angle until Unpin
            detector.Pin("crowpanel:1");
            Assert.Equal(GazeIntentState.Pinned, detector.Update(origin, forward, new[] { new GazeTarget("crowpanel:1", PosAtDegrees(175.0)) }, 5.0));
            Assert.Equal("crowpanel:1", detector.FocusedDeviceKey);
            detector.Unpin();
            Assert.Equal(GazeIntentState.Idle, detector.State);
        }

        [Fact]
        public void TangibleVolumeDialLogic_SnapsThrottlesCommitsOnReleaseAndBoundsIdempotencyKey()
        {
            string veryLongDeviceKey = "media:" + new string('a', 140);
            var dial = new TangibleVolumeDialLogic(veryLongDeviceKey, initialVolumePercent: 0);

            // Immediate burst up to SLIDER_BURST (8) at 5% steps
            for (int i = 1; i <= TangibleVolumeDialLogic.SliderBurst; i++)
            {
                double raw = (i * 5) + 1.2; // Tests immediate interpolation + 5% snapping
                VolumeDialUpdateResult res = dial.UpdateDial(raw, nowSeconds: 10.0);
                Assert.Equal(raw, res.DisplayedPercent, 3);
                Assert.Equal(i * 5, res.SnappedPercent);
                Assert.True(res.ShouldDispatch);
                Assert.False(res.Throttled);
                Assert.NotNull(res.Command);
                Assert.True(res.Command!.IdempotencyKey.Length <= TangibleVolumeDialLogic.MaxIdempotencyKeyLength);
            }

            // 9th immediate tick is throttled (burst exhausted, elapsed = 0s < MIN_INTERVAL_S = 0.5s)
            VolumeDialUpdateResult throttled = dial.UpdateDial(46.0, nowSeconds: 10.0);
            Assert.Equal(46.0, throttled.DisplayedPercent, 3);
            Assert.Equal(45, throttled.SnappedPercent);
            Assert.False(throttled.ShouldDispatch);
            Assert.True(throttled.Throttled);
            Assert.True(throttled.RetryAfterSeconds > 0.0);
            Assert.True(dial.HasPendingCommit);

            // Release commits final resting notch even while throttled
            VolumeDialUpdateResult commit = dial.Release(nowSeconds: 10.1);
            Assert.True(commit.ShouldDispatch);
            Assert.NotNull(commit.Command);
            Assert.True(commit.Command!.IsReleaseCommit);
            Assert.Equal(45, commit.Command.VolumePercent);
            Assert.True(commit.Command.IdempotencyKey.Length <= TangibleVolumeDialLogic.MaxIdempotencyKeyLength);
            Assert.False(dial.HasPendingCommit);

            // After 0.5s refill, next tick dispatches again
            VolumeDialUpdateResult afterRefill = dial.UpdateDial(50.0, nowSeconds: 10.65);
            Assert.True(afterRefill.ShouldDispatch);
            Assert.Equal(50, afterRefill.SnappedPercent);
        }

        [Fact]
        public void CapabilityTierManager_ClassifiesAndFallsBackGracefullyFromTier3ToTier2()
        {
            var webXr = CapabilityTierManager.Evaluate(new HeadsetHardwareProfile { IsWebXr = true });
            Assert.Equal(DeviceCapabilityTier.Tier1_LegacyWebXR, webXr.EffectiveTier);

            var quest2 = CapabilityTierManager.Evaluate(new HeadsetHardwareProfile
            {
                DeviceModel = "Quest 2",
                SupportsGrayscalePassthrough = true
            });
            Assert.Equal(DeviceCapabilityTier.Tier2_Quest2_Grayscale, quest2.EffectiveTier);

            var quest3Full = new HeadsetHardwareProfile
            {
                DeviceModel = "Quest 3",
                SupportsColorPassthrough = true,
                SupportsSceneMesh = true,
                SupportsDepthApi = true,
                UseScenePermissionGranted = true,
                DepthPermissionGranted = true
            };
            var manager = new CapabilityTierManager(quest3Full);
            Assert.Equal(DeviceCapabilityTier.Tier3_Quest3_Flagship, manager.Current.EffectiveTier);
            Assert.False(manager.Current.FallbackApplied);

            // Deny USE_SCENE -> graceful fallback Tier 3 -> Tier 2
            TierEvaluationResult fallbackScene = manager.ApplyPermissionChange(quest3Full, useSceneGranted: false, depthGranted: true);
            Assert.Equal(DeviceCapabilityTier.Tier3_Quest3_Flagship, fallbackScene.HardwareTier);
            Assert.Equal(DeviceCapabilityTier.Tier2_Quest2_Grayscale, fallbackScene.EffectiveTier);
            Assert.True(fallbackScene.FallbackApplied);
            Assert.False(fallbackScene.SceneOcclusionEnabled);

            // Deny Depth -> graceful fallback Tier 3 -> Tier 2
            TierEvaluationResult fallbackDepth = manager.ApplyPermissionChange(quest3Full, useSceneGranted: true, depthGranted: false);
            Assert.Equal(DeviceCapabilityTier.Tier2_Quest2_Grayscale, fallbackDepth.EffectiveTier);
            Assert.True(fallbackDepth.FallbackApplied);
            Assert.False(fallbackDepth.DepthOcclusionEnabled);
        }

        [Fact]
        public void CapabilityTierManager_ExposesQuest2ProfileAndRespectsForceQuest2TierOverride()
        {
            TierEvaluationResult quest2 = CapabilityTierManager.Evaluate(new HeadsetHardwareProfile
            {
                DeviceModel = "Meta Quest 2",
                SupportsGrayscalePassthrough = true
            });

            Assert.Equal(DeviceCapabilityTier.Tier2_Quest2_Grayscale, quest2.EffectiveTier);
            Assert.Equal(72, quest2.Profile.TargetDisplayFrequencyHz);
            Assert.Equal("High", quest2.Profile.FixedFoveatedRendering);
            Assert.Equal(2, quest2.Profile.MsaaLevel);
            Assert.Equal(90, quest2.Profile.MaxDrawCalls);
            Assert.Equal(100000, quest2.Profile.MaxTriangles);
            Assert.True(quest2.Profile.UseGrayscaleHighContrast);
            Assert.False(quest2.Profile.UseDepthOcclusion);
            Assert.False(quest2.Profile.UseSceneMesh);

            var quest3ForcedToQuest2 = new HeadsetHardwareProfile
            {
                DeviceModel = "Meta Quest 3",
                SupportsColorPassthrough = true,
                SupportsSceneMesh = true,
                SupportsDepthApi = true,
                UseScenePermissionGranted = true,
                DepthPermissionGranted = true,
                ForceQuest2Tier = true
            };

            TierEvaluationResult forced = CapabilityTierManager.Evaluate(quest3ForcedToQuest2);
            Assert.Equal(DeviceCapabilityTier.Tier3_Quest3_Flagship, forced.HardwareTier);
            Assert.Equal(DeviceCapabilityTier.Tier2_Quest2_Grayscale, forced.EffectiveTier);
            Assert.True(forced.FallbackApplied);
            Assert.False(forced.SceneOcclusionEnabled);
            Assert.False(forced.DepthOcclusionEnabled);
            Assert.Equal(72, forced.Profile.TargetDisplayFrequencyHz);
            Assert.Equal("High", forced.Profile.FixedFoveatedRendering);
            Assert.Equal(2, forced.Profile.MsaaLevel);
            Assert.Equal(90, forced.Profile.MaxDrawCalls);
            Assert.Equal(100000, forced.Profile.MaxTriangles);
            Assert.True(forced.Profile.UseGrayscaleHighContrast);
            Assert.False(forced.Profile.UseDepthOcclusion);
            Assert.False(forced.Profile.UseSceneMesh);

            var manager = new CapabilityTierManager(quest3ForcedToQuest2);
            TierEvaluationResult afterPermissionUpdate = manager.ApplyPermissionChange(
                quest3ForcedToQuest2,
                useSceneGranted: true,
                depthGranted: true);
            Assert.Equal(DeviceCapabilityTier.Tier2_Quest2_Grayscale, afterPermissionUpdate.EffectiveTier);

            TierEvaluationResult quest3 = CapabilityTierManager.Evaluate(new HeadsetHardwareProfile
            {
                DeviceModel = "Meta Quest 3",
                SupportsColorPassthrough = true,
                SupportsSceneMesh = true,
                SupportsDepthApi = true,
                UseScenePermissionGranted = true,
                DepthPermissionGranted = true
            });
            Assert.Equal(90, quest3.Profile.TargetDisplayFrequencyHz);
            Assert.Equal("Medium", quest3.Profile.FixedFoveatedRendering);
            Assert.Equal(4, quest3.Profile.MsaaLevel);
            Assert.Equal(130, quest3.Profile.MaxDrawCalls);
            Assert.Equal(200000, quest3.Profile.MaxTriangles);
            Assert.False(quest3.Profile.UseGrayscaleHighContrast);
            Assert.True(quest3.Profile.UseDepthOcclusion);
            Assert.True(quest3.Profile.UseSceneMesh);

            TierEvaluationResult webXr = CapabilityTierManager.Evaluate(new HeadsetHardwareProfile { IsWebXr = true });
            Assert.Equal(72, webXr.Profile.TargetDisplayFrequencyHz);
            Assert.Equal("Off", webXr.Profile.FixedFoveatedRendering);
            Assert.Equal(2, webXr.Profile.MsaaLevel);
            Assert.Equal(60, webXr.Profile.MaxDrawCalls);
            Assert.Equal(40000, webXr.Profile.MaxTriangles);
            Assert.False(webXr.Profile.UseGrayscaleHighContrast);
            Assert.False(webXr.Profile.UseDepthOcclusion);
            Assert.False(webXr.Profile.UseSceneMesh);
        }

        [Fact]
        public void DynamicControlBuilder_FiltersNeverBindUnavailableAndPaginatesMax12()
        {
            var caps = new List<CapabilityDescriptor>
            {
                // NEVER_BIND capability name
                new CapabilityDescriptor
                {
                    CapabilityId = "pc:1:pc_run",
                    DeviceKey = "pc:1",
                    Name = "pc_run",
                    Controllable = true,
                    Verified = "REAL_HARDWARE_VERIFIED",
                    Operations = new List<string> { "pc_run" }
                },
                // NEVER_BIND operation inside another capability
                new CapabilityDescriptor
                {
                    CapabilityId = "screen:1:ui",
                    DeviceKey = "screen:1",
                    Name = "screen_controls",
                    Controllable = true,
                    Verified = "REAL_HARDWARE_VERIFIED",
                    Operations = new List<string> { "ui_generate", "switch_page" }
                },
                // BLOCKED capability -> must be skipped
                new CapabilityDescriptor
                {
                    CapabilityId = "dev:blocked:ctrl",
                    DeviceKey = "dev:blocked",
                    Name = "media_control",
                    Controllable = true,
                    Verified = "BLOCKED",
                    Operations = new List<string> { "media_set" }
                }
            };

            // Add 26 valid controls -> total 27 valid controls (including switch_page) => 3 pages (12, 12, 3)
            for (int i = 0; i < 26; i++)
            {
                caps.Add(new CapabilityDescriptor
                {
                    CapabilityId = $"light:{i}:esphome_light",
                    DeviceKey = $"light:{i}",
                    Name = "esphome_light",
                    Controllable = true,
                    Reversible = true,
                    Verified = "REAL_HARDWARE_VERIFIED",
                    Reversibility = "EXACT",
                    Operations = new List<string> { $"light_toggle_{i}" }
                });
            }

            // Even if caller requests 50 per page, builder enforces <= 12
            DynamicControlCatalog catalog = DynamicControlBuilder.Build(caps, pageSize: 50);

            Assert.Equal(27, catalog.TotalControls);
            Assert.Equal(3, catalog.Pages.Count);
            Assert.Equal(12, catalog.Pages[0].Controls.Count);
            Assert.Equal(12, catalog.Pages[1].Controls.Count);
            Assert.Equal(3, catalog.Pages[2].Controls.Count);
            Assert.DoesNotContain(catalog.Pages.SelectMany(p => p.Controls), c => c.Operation == "pc_run" || c.Operation == "ui_generate");
            Assert.DoesNotContain(catalog.Pages.SelectMany(p => p.Controls), c => c.DeviceKey == "dev:blocked");
        }

        [Fact]
        public void HudScheduler_PrioritizesDeduplicatesAndEnforcesBoundedTtl()
        {
            double now = 100.0;
            var scheduler = new HudScheduler(clock: () => now, minTtlSeconds: 1.0, maxTtlSeconds: 10.0);

            scheduler.Publish(new HudEvent("telemetry.cpu", "pc1", "CPU 30%", HudPriority.Telemetry, ttlSeconds: 60.0, createdAtSeconds: now));
            scheduler.Publish(new HudEvent("ui.gaze", "lamp", "Lamp selected", HudPriority.Interaction, ttlSeconds: 4.0, createdAtSeconds: now));
            scheduler.Publish(new HudEvent("safety.refusal", "ota", "Action blocked", HudPriority.Critical, ttlSeconds: 0.1, createdAtSeconds: now));

            // Critical beats Interaction beats Telemetry; TTL 0.1s was clamped up to 1.0s
            HudEvent? top = scheduler.Current(now + 0.5);
            Assert.NotNull(top);
            Assert.Equal(HudPriority.Critical, top!.Priority);

            // After 1.1s, Critical expired -> Interaction is now top
            HudEvent? afterCritical = scheduler.Current(now + 1.1);
            Assert.NotNull(afterCritical);
            Assert.Equal(HudPriority.Interaction, afterCritical!.Priority);

            // Deduplication refreshes same DedupKey instead of adding a duplicate
            scheduler.Publish(new HudEvent("ui.gaze", "lamp", "Lamp toggled", HudPriority.Interaction, ttlSeconds: 4.0, createdAtSeconds: now + 2.0));
            IReadOnlyList<HudEvent> active = scheduler.GetActiveEvents(now + 2.5);
            Assert.Equal(2, active.Count);
            Assert.Equal("Lamp toggled", active[0].Message);

            // Telemetry TTL 60.0s was clamped down to maxTtlSeconds (10.0s)
            Assert.Null(scheduler.Current(now + 10.5));
        }

        [Fact]
        public async Task SpatialGatewayClient_EntersFrozenReadOnlyUnder3sAndBacksOffExponentially()
        {
            double now = 1000.0;
            int executeCalls = 0;

            var handler = new StubHttpMessageHandler(req =>
            {
                if (req.RequestUri!.AbsolutePath.EndsWith("/spatial/v1/pair", StringComparison.Ordinal))
                {
                    return JsonResponse(HttpStatusCode.OK, "{\"ok\":true,\"token\":\"tok-123\",\"role\":\"DEMO_OPERATOR\"}");
                }

                if (req.RequestUri.AbsolutePath.EndsWith("/spatial/v1/execute", StringComparison.Ordinal))
                {
                    executeCalls++;
                    return JsonResponse(HttpStatusCode.OK, "{\"ok\":true,\"transaction_id\":\"tx-1\"}");
                }

                return JsonResponse(HttpStatusCode.NotFound, "{\"error\":\"not_found\"}");
            });

            using var httpClient = new HttpClient(handler);
            using var client = new SpatialGatewayClient(
                new Uri("http://127.0.0.1:8765"),
                httpClient: httpClient,
                clock: () => now,
                networkLossTimeoutSeconds: 2.5,
                baseBackoffSeconds: 0.5,
                maxBackoffSeconds: 4.0);

            PairingResponse pair = await client.PairAsync(new PairingRequest { Pin = "123456" });
            Assert.True(pair.Ok);
            Assert.Equal(GatewayConnectionState.Connected, client.ConnectionState);

            // Healthy execution succeeds
            ExecuteResponse okExec = await client.ExecuteAsync(new ExecuteRequest { Primitive = "light_toggle", Consent = true });
            Assert.True(okExec.Ok);
            Assert.Equal(1, executeCalls);

            // Advance clock by 2.6s (< 3s threshold crossed) -> fail-closed FrozenReadOnly, no HTTP call issued
            now += 2.6;
            ExecuteResponse frozenExec = await client.ExecuteAsync(new ExecuteRequest { Primitive = "light_toggle", Consent = true });
            Assert.False(frozenExec.Ok);
            Assert.Equal("network_frozen_read_only", frozenExec.Code);
            Assert.True(client.IsReadOnlyFrozen);
            Assert.Equal(1, executeCalls);

            // Exponential backoff progression capped at maxBackoffSeconds
            Assert.Equal(0.5, client.ComputeReconnectDelaySeconds(1), 3);
            Assert.Equal(1.0, client.ComputeReconnectDelaySeconds(2), 3);
            Assert.Equal(2.0, client.ComputeReconnectDelaySeconds(3), 3);
            Assert.Equal(4.0, client.ComputeReconnectDelaySeconds(4), 3);
            Assert.Equal(4.0, client.ComputeReconnectDelaySeconds(5), 3);
        }

        private static HttpResponseMessage JsonResponse(HttpStatusCode status, string json)
        {
            return new HttpResponseMessage(status)
            {
                Content = new StringContent(json, Encoding.UTF8, "application/json")
            };
        }

        private sealed class StubHttpMessageHandler : HttpMessageHandler
        {
            private readonly Func<HttpRequestMessage, HttpResponseMessage> _responder;

            public StubHttpMessageHandler(Func<HttpRequestMessage, HttpResponseMessage> responder)
            {
                _responder = responder;
            }

            protected override Task<HttpResponseMessage> SendAsync(HttpRequestMessage request, CancellationToken cancellationToken)
            {
                return Task.FromResult(_responder(request));
            }
        }
    }
}
