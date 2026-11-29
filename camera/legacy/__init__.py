"""
camera/legacy

Hardware bring-up helpers kept for the manual probe scripts in tests/
(e.g. tests/test_depth_only.py). Nothing in the production pipeline
imports from here; production code uses camera.camera_manager.CameraManager
via camera.device.OakFrameSource. These modules import DepthAI at module
level, so importing them requires the DepthAI runtime.
"""
