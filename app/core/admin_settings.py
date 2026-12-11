"""Shared administration operations, independent of Qt and network transports.

Call configuration operations on the PC application thread. A future remote API
must authenticate the owner and dispatch to that thread; this module grants no
access by itself. Camera network operations may run on a worker thread.
"""
from __future__ import annotations

from dataclasses import dataclass
from contextlib import closing
import copy
import logging

from .smartphone_camera import SmartphoneCameraClient
from .routine_profiles import FEATURE_SETTINGS, RoutineProfiles, validate_values, validate_camera

MOBILE_FEATURES = FEATURE_SETTINGS


@dataclass(frozen=True)
class SettingResult:
    application: str  # "immediate" or "restart"
    data: dict | None = None


class AdminSettingsService:
    """Explicit settings allowlist; never export the complete configuration."""

    def __init__(self, config, sound_preview=None, events=None, event_changes_allowed=None, status_reader=None,
                 feature_applier=None, segmentation_applier=None, segmentation_changes_allowed=None,
                 camera_source_reader=None, retry_services=None, screen_reader=None, theme_applier=None):
        self._config = config
        self._sound_preview = sound_preview
        self._events = events
        self._event_changes_allowed = event_changes_allowed
        self._status_reader = status_reader
        self._feature_applier = feature_applier
        self._segmentation_applier = segmentation_applier
        self._segmentation_changes_allowed = segmentation_changes_allowed
        self._camera_source_reader = camera_source_reader
        self._retry_services = retry_services
        self._screen_reader = screen_reader
        self._theme_applier = theme_applier
        self._guest_directory = None

    def directory(self):
        from .guest_directory import GuestDirectory
        if self._events is None:
            raise ValueError("Gestion des invités indisponible.")
        if self._guest_directory is None:
            self._guest_directory = GuestDirectory(self._events)
        return self._guest_directory

    def directory_operation(self, body):
        operation = body.get("operation")
        directory = self.directory()
        if operation == "directoryRead":
            if set(body) not in ({"operation", "query", "offset", "groupId", "eventId"},
                                  {"operation", "query", "offset", "groupId", "eventId", "onlyEvent"}):
                raise ValueError("Recherche d'invités invalide.")
            return SettingResult("immediate", directory.page(body["query"], body["offset"], body["groupId"], body["eventId"], body.get("onlyEvent", False)))
        self._require_profile_home()
        if operation == "directoryImport":
            if set(body) != {"operation", "expectedRevision"}:
                raise ValueError("Import invalide.")
            from .guests import GuestListError
            try:
                count, skipped = directory.import_file(self._config.fichier_invites, body["expectedRevision"])
            except GuestListError:
                raise ValueError("La liste configurée sur le PC est introuvable, ouverte ou illisible. Vérifie-la sur le PC ; tu peux aussi créer des fiches directement.") from None
            return SettingResult("immediate", {"imported": count, "skipped": skipped})
        directory.mutate(body)
        return SettingResult("immediate")

    def preview_sound(self, active: bool, volume: int) -> None:
        """Apply live feedback without writing on every slider movement."""
        if self._sound_preview is not None:
            self._sound_preview(active, volume)

    def snapshot(self) -> dict:
        cfg = self._config
        result = {
            "countdownSeconds": cfg.duree_decompte,
            "screensaverPhotoCount": cfg.nb_photos_veille,
            "sound": {"active": cfg.son_active, "volume": cfg.son_volume},
            "mainScreen": cfg.ecran_principal,
            "camera": {"source": cfg.camera_source, "application": "restart",
                       "mobileSelectionSupported": True},
            "features": self._feature_values(),
            "captureOptions": self._capture_options(),
            "backupConfigured": cfg.dossier_sauvegarde is not None,
            "retryServicesSupported": self._retry_services is not None,
            "segmentation": {"mode": cfg.mode_detourage,
                             "changesAllowed": bool(self._segmentation_changes_allowed
                                                    and self._segmentation_changes_allowed())},
        }
        if self._camera_source_reader is not None:
            result["camera"]["activeSource"] = self._camera_source_reader()
        if self._screen_reader is not None:
            result["availableScreens"] = self._screen_reader()
        if self._events is not None:
            active = self._events.active_event()
            result["event"] = {
                "id": active.id if active else "",
                "name": active.name if active else "Aucun événement actif",
                "changesAllowed": bool(self._event_changes_allowed and self._event_changes_allowed()),
                "preparation": copy.deepcopy(getattr(active, "preparation", {})) if active else {},
            }
        if self._status_reader is not None:
            result["services"] = self._status_reader()
        result["profiles"] = self.profiles_snapshot()
        if self._events is not None:
            result["eventPreparation"] = self.event_preparation_snapshot()
            result["guestDirectory"] = self.directory().summary()
        return result

    def event_preparation_snapshot(self):
        from .themes import installed_themes
        active = self._events.active_event() if self._events else None
        return {"themes": installed_themes(self._config), "currentTheme": self._config.theme,
                "expected": {"eventId": active.id if active else "", "theme": self._config.theme,
                             "values": self.routine_values()}}

    def plan_event(self, body):
        """Validate the reviewed choices again just before starting, including profile revision."""
        from .events import event_name
        if (not isinstance(body, dict) or set(body) not in (
                {"operation", "name", "theme", "profileId", "profileRevision", "expected"},
                {"operation", "name", "theme", "profileId", "profileRevision", "expected", "guests"})
                or body["operation"] != "eventPrepareStart"):
            raise ValueError("Préparation d’événement invalide.")
        if not self._events or not self._event_changes_allowed or not self._event_changes_allowed():
            raise ValueError("Reviens à l'accueil et termine les prises en cours avant de démarrer l’événement.")
        snapshot = self.event_preparation_snapshot()
        if body["expected"] != snapshot["expected"]:
            raise ValueError("L’événement ou les réglages ont changé. Actualise puis vérifie la préparation.")
        validate_values(body["expected"]["values"])
        theme = next((item for item in snapshot["themes"] if item["id"] == body["theme"]), None)
        if theme is None:
            raise ValueError("Ce thème n'est plus disponible sur le PC. Actualise la préparation.")
        profile = None
        if body["profileId"] or body["profileRevision"]:
            import re
            if any(not isinstance(body[key], str) or not re.fullmatch(r"[a-f0-9]{32}", body[key])
                   for key in ("profileId", "profileRevision")):
                raise ValueError("Référence de profil invalide.")
            profile = self._profiles().get(body["profileId"], body["profileRevision"])
        elif body["profileId"] != "" or body["profileRevision"] != "":
            raise ValueError("Référence de profil invalide.")
        values = profile["values"] if profile else snapshot["expected"]["values"]
        if values["backup"] and not snapshot["expected"]["values"]["backup"] and self._config.dossier_sauvegarde is None:
            raise ValueError("Configure d'abord un dossier de sauvegarde sur le PC ou choisis un autre profil.")
        selection = body.get("guests")
        if selection is not None:
            if not isinstance(selection, dict) or set(selection) != {"mode", "groupIds", "revision"}:
                raise ValueError("Liste d'invités invalide.")
            directory = self.directory()
            with closing(self._events._connect()) as db:
                if directory.revision(db) != selection["revision"]:
                    raise ValueError("Les invités ou groupes ont changé. Actualise la préparation.")
                directory.roster_ids(db, selection["mode"], selection["groupIds"])
        return {"name": event_name(body["name"]), "theme": theme, "profile": profile,
                "values": copy.deepcopy(values), "guests": copy.deepcopy(selection)}

    def start_prepared_event(self, body):
        plan = self.plan_event(body)
        old_values, old_theme = self.routine_values(), self._config.theme
        settings_written = False
        def save_settings():
            nonlocal settings_written
            if old_values != plan["values"] or old_theme != plan["theme"]["id"]:
                self._config.save_routine_profile(plan["values"], theme=plan["theme"]["id"])
                settings_written = True
        try:
            event = self._events.start_event(name=plan["name"],
                preparation={key: copy.deepcopy(plan[key]) for key in ("theme", "profile", "values")},
                before_commit=save_settings, guest_selection=plan["guests"])
        except Exception:
            if settings_written:
                try:
                    self._config.save_routine_profile(old_values, theme=old_theme)
                except Exception as rollback_error:
                    logging.getLogger(__name__).exception("Restauration des réglages d’événement impossible")
                    raise RuntimeError("L’événement n'a pas démarré ; vérifie les réglages PC avant de réessayer.") from rollback_error
            raise
        # Camera settings are deliberately not sent to the phone by this operation.
        try:
            if old_theme != plan["theme"]["id"] and self._theme_applier:
                self._theme_applier()
            if old_values != plan["values"]:
                self.preview_sound(plan["values"]["soundActive"], plan["values"]["soundVolume"])
            changed = {key for key in MOBILE_FEATURES if old_values[key] != plan["values"][key]}
            if changed and self._feature_applier:
                self._feature_applier(changed)
        except Exception as error:
            raise RuntimeError("L’événement est démarré et ses choix sont enregistrés. Recharge la configuration sur le PC pour terminer leur application.") from error
        return event

    def routine_values(self):
        cfg = self._config
        return {"countdownSeconds": cfg.duree_decompte, **self._capture_options(),
                "soundActive": cfg.son_active, "soundVolume": cfg.son_volume, **self._feature_values()}

    def _profiles(self):
        return RoutineProfiles(self._config.dossier_donnees / "profils-soiree.json")

    def camera_profile_url(self):
        """Local UI only; this address and its token are never part of a snapshot/profile."""
        url = self._config.smartphone_preview_url
        if not url:
            raise ValueError("Configure d'abord l'adresse de la caméra smartphone sur le PC.")
        return url

    def duplicate_profile(self, profile_id, revision, name):
        self._require_profile_home()
        store = self._profiles()
        item = store.get(profile_id, revision)
        return store.save(name, item["values"], camera=item.get("camera"))

    def import_profiles(self, incoming, expected_revision):
        self._require_profile_home()
        return self._profiles().import_profiles(incoming, expected_revision)

    def _require_profile_home(self):
        if not self._event_changes_allowed or not self._event_changes_allowed():
            raise ValueError("Reviens à l'accueil et termine les prises en cours avant de gérer les profils.")

    def profiles_snapshot(self):
        try:
            return {"available": True, "cameraSupported": True, "items": self._profiles().list(), "current": self.routine_values(),
                    "changesAllowed": bool(self._event_changes_allowed and self._event_changes_allowed())}
        except (ValueError, OSError, AttributeError) as exc:
            return {"available": False, "error": (str(exc) if isinstance(exc, ValueError)
                                                   else "Profils indisponibles sur le PC.")}

    def profile_operation(self, body):
        operation = body.get("operation")
        keys = {"operation", "expected"}
        if operation in {"profileCreate", "profileUpdate"}:
            keys.add("name")
            if "values" in body:
                keys.add("values")
        if operation in {"profileUpdate", "profileApply"}:
            keys.update({"id", "revision"})
        if operation in {"profileCameraSave", "profileCameraCheck"}:
            keys.update({"id", "revision"})
            if operation == "profileCameraSave":
                keys.add("camera")
        if operation not in {"profileCreate", "profileUpdate", "profileApply", "profileCameraSave", "profileCameraCheck"} or set(body) != keys:
            raise ValueError("Opération de profil invalide.")
        if operation != "profileCreate":
            import re
            if any(not isinstance(body[k], str) or not re.fullmatch(r"[a-f0-9]{32}", body[k]) for k in ("id", "revision")):
                raise ValueError("Référence de profil invalide.")
        self._require_profile_home()
        expected = validate_values(body["expected"])
        if expected != self.routine_values():
            raise ValueError("Les réglages ont changé. Actualise et vérifie les différences avant de continuer.")
        # New Android clients include edited form values. Older clients still save the PC values.
        values = validate_values(body.get("values", expected))
        store = self._profiles()
        if operation == "profileCreate":
            store.save(body["name"], values)
        elif operation == "profileUpdate":
            store.save(body["name"], values, body["id"], body["revision"])
        elif operation in {"profileCameraSave", "profileCameraCheck"}:
            item = store.get(body["id"], body["revision"])
            if operation == "profileCameraSave":
                store.save(item["name"], item["values"], item["id"], item["revision"], validate_camera(body["camera"]))
            elif "camera" not in item:
                raise ValueError("Ce profil ne contient pas encore de réglages caméra.")
        else:
            target = store.get(body["id"], body["revision"])["values"]
            if target["backup"] and not expected["backup"] and self._config.dossier_sauvegarde is None:
                raise ValueError("Configure d'abord un dossier de sauvegarde sur le PC.")
            if target != expected:
                self._config.save_routine_profile(target)
                self.preview_sound(target["soundActive"], target["soundVolume"])
                changed = {key for key in MOBILE_FEATURES if target[key] != expected[key]}
                if changed and self._feature_applier is not None:
                    self._feature_applier(changed)
        return SettingResult("immediate")

    def start_event(self):
        if self._events is None:
            raise ValueError("Gestion des événements indisponible.")
        return self._events.start_event()

    def end_event(self):
        if self._events is None:
            raise ValueError("Gestion des événements indisponible.")
        return self._events.end_event()

    def set_countdown(self, seconds: int) -> SettingResult:
        self._config.save_countdown_settings(seconds)
        return SettingResult("immediate")

    def set_screensaver_photo_count(self, count: int) -> SettingResult:
        self._config.save_screensaver_photo_count(count)
        return SettingResult("immediate")

    def set_sound(self, active: bool, volume: int) -> SettingResult:
        self._config.save_sound_settings(active, volume)
        return SettingResult("immediate")

    def set_main_screen(self, name: str) -> SettingResult:
        self._config.save_main_screen(name)
        return SettingResult("restart")

    def set_camera(self, source: str, url: str) -> SettingResult:
        self._config.save_camera_settings(source, url)
        # CameraWorker keeps its active source captured at startup; these values
        # describe the saved selection for the next launch.
        self._config.camera_source = source
        self._config.smartphone_preview_url = url.strip()
        return SettingResult("restart")

    def set_segmentation(self, mode: str) -> SettingResult:
        self._config.save_detourage_mode(mode)
        if self._segmentation_applier is not None:
            self._segmentation_applier()
        return SettingResult("immediate")

    def apply_mobile(self, body: dict) -> SettingResult:
        """One validated operation per request, avoiding partial multi-setting saves."""
        operation = body.get("operation")
        if operation in {"directoryRead", "directoryImport", "personSave", "personDelete", "groupSave", "groupDelete", "eventGuest", "eventGuestsCompose"}:
            return self.directory_operation(body)
        if operation == "eventPrepareStart":
            self.start_prepared_event(body)
            return SettingResult("immediate")
        if operation in {"profileCreate", "profileUpdate", "profileApply", "profileCameraSave", "profileCameraCheck"}:
            return self.profile_operation(body)
        if operation == "mainScreen":
            name, expected = body.get("name"), body.get("expected")
            if (set(body) != {"operation", "name", "expected"}
                    or not isinstance(name, str) or not isinstance(expected, str)):
                raise ValueError("Écran invalide.")
            if expected != self._config.ecran_principal:
                raise ValueError("L'écran a changé sur le PC. Actualise avant d'enregistrer.")
            if self._screen_reader is None or name not in {s["name"] for s in self._screen_reader()}:
                raise ValueError("Cet écran n'est plus disponible sur le PC.")
            return self.set_main_screen(name) if name != expected else SettingResult("restart")
        if operation == "retryServices":
            if set(body) != {"operation"} or self._retry_services is None:
                raise ValueError("Relance des files indisponible.")
            self._retry_services()
            return SettingResult("immediate")
        if operation == "captureOptions":
            values, expected = body.get("values"), body.get("expected")
            keys = {"poses", "betweenPoses", "mirror", "liveBackground"}
            if (set(body) != {"operation", "values", "expected"}
                    or not isinstance(values, dict) or not isinstance(expected, dict)
                    or set(values) != keys or set(expected) != keys
                    or any(type(item.get("poses")) is not int or not 1 <= item["poses"] <= 6
                           or type(item.get("betweenPoses")) is not int or not 1 <= item["betweenPoses"] <= 10
                           or type(item.get("mirror")) is not bool or type(item.get("liveBackground")) is not bool
                           for item in (values, expected))):
                raise ValueError("Options de prise de vue invalides.")
            if not self._event_changes_allowed or not self._event_changes_allowed():
                raise ValueError("Reviens à l'accueil du photobooth avant de modifier les options photo.")
            if expected != self._capture_options():
                raise ValueError("Les options photo ont changé sur le PC. Actualise les réglages avant d'enregistrer.")
            if values != expected:
                self._config.save_capture_options(values["poses"], values["betweenPoses"],
                                                  values["mirror"], values["liveBackground"])
            return SettingResult("immediate")
        if operation == "cameraSource":
            source, expected = body.get("source"), body.get("expectedSource")
            if (set(body) != {"operation", "source", "expectedSource"}
                    or not isinstance(source, str) or source not in {"webcam", "smartphone"}
                    or not isinstance(expected, str) or expected not in {"webcam", "smartphone"}):
                raise ValueError("Source caméra invalide.")
            if expected != self._config.camera_source:
                raise ValueError("La source caméra a changé sur le PC. Actualise les réglages avant d'enregistrer.")
            if source != expected:
                try:
                    result = self.set_camera(source, self._config.smartphone_preview_url)
                except ValueError as exc:
                    if source == "smartphone":
                        raise ValueError("Configure d'abord l'adresse de la caméra smartphone dans l'administration du PC.") from exc
                    raise
                return result
            return SettingResult("restart")
        if operation == "segmentation":
            mode = body.get("mode")
            if (set(body) != {"operation", "mode", "expectedMode"} or not isinstance(mode, str)
                    or mode not in {"ia", "fond_vert"} or not isinstance(body.get("expectedMode"), str)):
                raise ValueError("Mode de détourage invalide.")
            if not self._segmentation_changes_allowed or not self._segmentation_changes_allowed():
                raise ValueError("Reviens à l'accueil et attends que la caméra soit libérée avant de changer le détourage.")
            if body["expectedMode"] != self._config.mode_detourage:
                raise ValueError("Le détourage a changé sur le PC. Actualise les réglages avant d'enregistrer.")
            if mode != self._config.mode_detourage:
                return self.set_segmentation(mode)
            return SettingResult("immediate")
        if operation == "features":
            values, expected = body.get("values"), body.get("expected")
            if (set(body) != {"operation", "values", "expected"}
                    or not isinstance(values, dict) or not isinstance(expected, dict)
                    or set(values) != set(MOBILE_FEATURES) or set(expected) != set(MOBILE_FEATURES)
                    or any(type(value) is not bool for value in [*values.values(), *expected.values()])):
                raise ValueError("Liste des fonctions invalide.")
            if not self._event_changes_allowed or not self._event_changes_allowed():
                raise ValueError("Reviens à l'accueil du photobooth avant de modifier les fonctions proposées aux invités.")
            current = self._feature_values()
            if expected != current:
                raise ValueError("Les fonctions ont changé sur le PC. Actualise les réglages avant d'enregistrer.")
            if values["backup"] and not current["backup"] and self._config.dossier_sauvegarde is None:
                raise ValueError("Configure d'abord un dossier de sauvegarde sur le PC.")
            changed = {key for key in values if values[key] != current[key]}
            if changed:
                self._config.save_activation_settings({MOBILE_FEATURES[key][:2]: values[key] for key in changed})
                if self._feature_applier is not None:
                    self._feature_applier(changed)
            return SettingResult("immediate")
        if operation in {"eventStart", "eventEnd"}:
            if (set(body) != {"operation", "expectedEventId"}
                    or not isinstance(body.get("expectedEventId"), str)):
                raise ValueError("Référence d’événement attendue.")
            if not self._event_changes_allowed or not self._event_changes_allowed():
                raise ValueError("Reviens à l'accueil du photobooth et attends la fin des opérations en cours.")
            if self._events is None:
                raise ValueError("Gestion des événements indisponible.")
            active = self._events.active_event()
            if (active.id if active else "") != body["expectedEventId"]:
                raise ValueError("L’événement a changé. Actualise les réglages avant de confirmer à nouveau.")
            if operation == "eventStart":
                self.start_event()
            else:
                self.end_event()
            return SettingResult("immediate")
        if operation in {"countdown", "screensaver"}:
            value = body.get("value")
            if set(body) != {"operation", "value"} or type(value) is not int:
                raise ValueError("Une valeur entière est attendue.")
            return self.set_countdown(value) if operation == "countdown" else self.set_screensaver_photo_count(value)
        if operation == "sound":
            active, volume = body.get("active"), body.get("volume")
            if (set(body) != {"operation", "active", "volume"} or type(active) is not bool
                    or type(volume) is not int or not 0 <= volume <= 100):
                raise ValueError("Réglages sonores invalides.")
            result = self.set_sound(active, volume)
            self.preview_sound(active, volume)
            return result
        raise ValueError("Ce réglage n'est pas encore accessible depuis le téléphone.")

    def _feature_values(self) -> dict:
        return {key: bool(getattr(self._config, item[2])) for key, item in MOBILE_FEATURES.items()}

    def _capture_options(self) -> dict:
        cfg = self._config
        return {"poses": getattr(cfg, "nb_poses", 4), "betweenPoses": getattr(cfg, "pm_decompte_entre_poses", 2),
                "mirror": getattr(cfg, "miroir", True), "liveBackground": getattr(cfg, "apercu_incruste", True)}


def camera_admin_action(url: str, operation: str, zoom=None, exposure=None) -> tuple[str, dict]:
    """Blocking camera operation, shared by local and future remote admin UIs."""
    if operation not in {"info", "apply", "focus"}:
        raise ValueError("Opération caméra inconnue.")
    client = SmartphoneCameraClient(url)
    status = client.connection_status()
    ready = status["ready"]
    if operation == "apply":
        settings = client.camera_settings("zoom", zoom)
        if settings["exposureSupported"] and exposure is not None:
            settings = client.camera_settings("exposure", exposure)
        message = "Zoom et exposition appliqués et mémorisés sur le téléphone."
    elif operation == "focus":
        settings = client.camera_settings("focus")
        message = ("Mise au point effectuée au centre." if settings.get("focused") else
                   "Mise au point demandée, mais le téléphone n'a pas confirmé la netteté.")
    else:
        settings = client.camera_settings()
        message = ("Téléphone connecté : aperçu disponible." if ready else
                   "Téléphone connecté, mais aucune image d'aperçu disponible pour le moment.")
        device = status.get("device")
        if isinstance(device, dict):
            parts = []
            battery = device.get("batteryPercent")
            plugged = device.get("plugged")
            if type(battery) is int and 0 <= battery <= 100:
                suffix = " · branché" if plugged is True else " · sur batterie" if plugged is False else ""
                parts.append(f"Batterie : {battery} %{suffix}")
            thermal = device.get("thermalStatus")
            labels = ("normal", "léger", "modéré", "élevé", "critique", "urgence", "arrêt imminent")
            if type(thermal) is int and 0 <= thermal < len(labels):
                parts.append(f"État thermique Android : {labels[thermal]}")
            storage = device.get("storageAvailableBytes")
            if type(storage) is int and storage >= 0:
                parts.append(f"Stockage libre : {storage // (1024 * 1024)} Mio")
            if parts:
                message += "\n" + "\n".join(parts)
    return message, settings
