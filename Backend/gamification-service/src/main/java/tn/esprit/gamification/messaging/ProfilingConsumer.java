package tn.esprit.gamification.messaging;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.amqp.core.Message;
import org.springframework.amqp.rabbit.annotation.RabbitListener;
import org.springframework.stereotype.Component;
import tn.esprit.gamification.client.ProfileClient;
import tn.esprit.gamification.client.ProfileDTO;
import tn.esprit.gamification.messaging.event.InboundPayloads.ProfileCompleted;
import tn.esprit.gamification.messaging.event.PlatformEvent;
import tn.esprit.gamification.service.EventProcessingService;

import java.nio.charset.StandardCharsets;
import java.time.Instant;

/**
 * Reçoit les messages du Profiling Service (exchange "profils.crees") et donne les points du profil.
 * Le message est un simple texte : "Nouveau profil créé : 101".
 */
@Component
public class ProfilingConsumer {

    private static final Logger log = LoggerFactory.getLogger(ProfilingConsumer.class);

    private final ProfileClient profileClient;
    private final EventProcessingService processingService;

    public ProfilingConsumer(ProfileClient profileClient, EventProcessingService processingService) {
        this.profileClient = profileClient;
        this.processingService = processingService;
    }

    @RabbitListener(queues = "${gamification.rabbit.profiles-queue}")
    public void onProfilCree(Message message) {
        String text = new String(message.getBody(), StandardCharsets.UTF_8);
        String studentId = extraireStudentId(text);
        log.info("Message reçu de Profiling : profil de l'étudiant {}", studentId);

        // Appel SYNCHRONE (OpenFeign) : on vérifie que le profil existe vraiment avant de donner des points
        ProfileDTO profile = profileClient.getProfile(studentId);

        // eventId construit avec l'étudiant : un même profil ne rapporte des points qu'une seule fois
        processingService.handle(RabbitConfig.PROFILE_COMPLETED, new PlatformEvent(
                "profil-cree:" + profile.studentId(),
                RabbitConfig.PROFILE_COMPLETED,
                Instant.now(),
                new ProfileCompleted(profile.studentId(), null, Instant.now())));
    }

    /** L'identifiant est écrit après le dernier " : ". */
    static String extraireStudentId(String text) {
        int index = text.lastIndexOf(" : ");
        String studentId = index < 0 ? "" : text.substring(index + 3).trim();
        if (studentId.isEmpty()) {
            throw new IllegalArgumentException("Message de Profiling illisible : " + text);
        }
        return studentId;
    }
}
