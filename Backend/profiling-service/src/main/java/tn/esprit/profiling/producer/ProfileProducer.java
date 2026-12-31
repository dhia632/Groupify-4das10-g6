package tn.esprit.profiling.producer;

import org.springframework.amqp.rabbit.core.RabbitTemplate;
import org.springframework.stereotype.Service;
import tn.esprit.profiling.config.RabbitMQConfig;

@Service
public class ProfileProducer {

    private final RabbitTemplate rabbitTemplate;

    public ProfileProducer(RabbitTemplate rabbitTemplate) {
        this.rabbitTemplate = rabbitTemplate;
    }

    public void envoyerNotification(String message) {
        rabbitTemplate.convertAndSend(RabbitMQConfig.EXCHANGE, "", message);
        System.out.println("Notification envoyée à RabbitMQ : " + message);
    }
}