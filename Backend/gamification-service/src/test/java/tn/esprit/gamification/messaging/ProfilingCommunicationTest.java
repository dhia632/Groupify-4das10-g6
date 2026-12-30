package tn.esprit.gamification.messaging;

import org.junit.jupiter.api.Test;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;

/** Vérifie que le message du Profiling Service est bien lu par la gamification. */
class ProfilingCommunicationTest {

    @Test
    void trouveLeNumeroDeLEtudiantDansLeMessage() {
        assertEquals("101", ProfilingConsumer.extraireStudentId("Nouveau profil créé : 101"));
    }

    @Test
    void refuseUnMessageIllisible() {
        assertThrows(IllegalArgumentException.class, () -> ProfilingConsumer.extraireStudentId("bonjour"));
    }
}
